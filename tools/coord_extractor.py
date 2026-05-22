#!/usr/bin/env python3
"""좌표 추출기 v2

P : Blue Archive 창 캡처 (뷰어 내에서도 P 키로 재캡처)

뷰어 조작
  드래그                  : 새 영역 선택
  선택 내부 드래그         : 영역 이동
  핸들(8방향) 드래그       : 영역 크기 조절
  마우스 휠               : 이미지 확대/축소 (커서 중심)
  Space + 좌클릭 드래그    : 이미지 패닝
  가운데 버튼 드래그       : 이미지 패닝
  영역 확정 시            : 클립보드 자동 복사
  P                       : 재캡처
  ESC                     : 뷰어 닫기
"""
from __future__ import annotations

import ctypes
import tkinter as tk
from tkinter import messagebox

import win32api
import win32con
import win32gui
from PIL import Image, ImageDraw, ImageGrab, ImageTk
from pynput import keyboard as kb

# ── DPI 인식 ─────────────────────────────────────────────────────────────────
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass

# ── 설정 ─────────────────────────────────────────────────────────────────────
WINDOW_NAME      = "Blue Archive"
CAPTURE_KEY      = kb.KeyCode.from_char("p")
VIEWER_DEFAULT_W = 1280
VIEWER_DEFAULT_H = 740


# ── 창 캡처 ──────────────────────────────────────────────────────────────────

def _find_hwnd(title: str) -> int | None:
    found: list[int] = []
    def _cb(hwnd, _):
        if win32gui.IsWindowVisible(hwnd) and title.lower() in win32gui.GetWindowText(hwnd).lower():
            found.append(hwnd)
    win32gui.EnumWindows(_cb, None)
    return found[0] if found else None


def _is_fullscreen(hwnd: int) -> bool:
    sw = win32api.GetSystemMetrics(win32con.SM_CXSCREEN)
    sh = win32api.GetSystemMetrics(win32con.SM_CYSCREEN)
    l, t, r, b = win32gui.GetWindowRect(hwnd)
    return l <= 0 and t <= 0 and r >= sw and b >= sh


def capture_ba() -> Image.Image | None:
    hwnd = _find_hwnd(WINDOW_NAME)
    if not hwnd:
        return None
    if _is_fullscreen(hwnd):
        l, t, r, b = win32gui.GetWindowRect(hwnd)
    else:
        cl, ct = win32gui.ClientToScreen(hwnd, (0, 0))
        cw, ch = win32gui.GetClientRect(hwnd)[2:]
        l, t, r, b = cl, ct, cl + cw, ct + ch
    return ImageGrab.grab(bbox=(l, t, r, b))


# ── 뷰어 창 ──────────────────────────────────────────────────────────────────

class CaptureViewer(tk.Toplevel):
    _HS_HIT    = 9          # 핸들 히트 판정 반폭 (invisible, resize still works)
    _SEL_COLOR = "#00ff00"

    # 핸들별 커서
    _HANDLE_CURSORS: dict[str, str] = {
        "NW": "top_left_corner",    "N": "top_side",     "NE": "top_right_corner",
        "W":  "left_side",                               "E":  "right_side",
        "SW": "bottom_left_corner", "S": "bottom_side",  "SE": "bottom_right_corner",
    }

    def __init__(self, master: tk.Tk, image: Image.Image,
                 on_recapture=None) -> None:
        super().__init__(master)
        self.title(
            "좌표 추출기  │  드래그: 선택  │  Space+드래그 / 가운데버튼: 패닝"
            "  │  휠: 확대  │  P: 재캡처  │  ESC: 닫기"
        )
        self.geometry(f"{VIEWER_DEFAULT_W}x{VIEWER_DEFAULT_H}")

        self._orig = image
        self._iw, self._ih = image.size
        self._on_recapture = on_recapture

        # 뷰포트
        self._zoom  = 1.0
        self._pan_x = 0.0
        self._pan_y = 0.0

        # 선택 영역: 원본 이미지 픽셀 좌표 (항상 x0≤x1, y0≤y1)
        self._sel: tuple[float, float, float, float] | None = None

        # LMB 드래그 상태
        self._mode   = "idle"   # idle / selecting / moving / resizing
        self._drag0  = (0, 0)   # 드래그 시작 canvas 좌표
        self._pan0   = (0.0, 0.0)
        self._sel0: tuple[float, float, float, float] | None = None
        self._handle: str | None = None   # 활성 resize 핸들 이름

        # Space 키 패닝
        self._space     = False
        self._space_drag = False   # Space+LMB 드래그 중

        # 가운데 버튼 패닝 (mode 와 독립)
        self._mid_pan  = False
        self._mid_drg0 = (0, 0)
        self._mid_pan0 = (0.0, 0.0)

        # 렌더링
        self._photo     = None
        self._resize_job = None

        self._build_ui()
        self.after(60, self._fit_and_render)

    # ── UI ───────────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        self._canvas = tk.Canvas(self, bg="#181818", cursor="crosshair",
                                 highlightthickness=0)
        self._canvas.pack(fill="both", expand=True)

        self._status = tk.StringVar(value="F10 으로 캡처하세요")
        tk.Label(self, textvariable=self._status, anchor="w",
                 font=("Courier", 9), fg="#aaaaaa", bg="#222222",
                 padx=6, pady=2).pack(fill="x")

        c = self._canvas
        c.bind("<ButtonPress-1>",    self._on_lpress)
        c.bind("<B1-Motion>",        self._on_ldrag)
        c.bind("<ButtonRelease-1>",  self._on_lrelease)
        c.bind("<ButtonPress-2>",    self._on_mpress)
        c.bind("<B2-Motion>",        self._on_mdrag)
        c.bind("<ButtonRelease-2>",  self._on_mrelease)
        c.bind("<MouseWheel>",       self._on_wheel)
        c.bind("<Motion>",           self._on_motion)

        self.bind("<KeyPress-space>",   self._spc_down)
        self.bind("<KeyRelease-space>", self._spc_up)
        self.bind("<FocusOut>",  lambda _: self._reset_space())
        self.bind("<Escape>",    lambda _: self.destroy())
        self.bind("<p>",         lambda _: self._on_recapture and self._on_recapture())
        self.bind("<Configure>", self._on_resize)
        self.focus_force()

    # ── 좌표 변환 ────────────────────────────────────────────────────────────

    def _c2i(self, cx: float, cy: float) -> tuple[float, float]:
        """Canvas px → 원본 이미지 px."""
        return (cx - self._pan_x) / self._zoom, (cy - self._pan_y) / self._zoom

    def _i2c(self, ix: float, iy: float) -> tuple[float, float]:
        """원본 이미지 px → Canvas px."""
        return ix * self._zoom + self._pan_x, iy * self._zoom + self._pan_y

    def _clamp(self, ix: float, iy: float) -> tuple[float, float]:
        return max(0.0, min(float(self._iw), ix)), max(0.0, min(float(self._ih), iy))

    # ── 렌더링 ───────────────────────────────────────────────────────────────

    def _fit_and_render(self) -> None:
        cw = self._canvas.winfo_width()
        ch = self._canvas.winfo_height()
        if cw < 2 or ch < 2:
            return
        scale = min(cw / self._iw, ch / self._ih, 1.0)
        self._zoom  = scale
        self._pan_x = (cw - self._iw * scale) / 2
        self._pan_y = (ch - self._ih * scale) / 2
        self._render()

    def _render(self) -> None:
        cw = self._canvas.winfo_width()
        ch = self._canvas.winfo_height()
        if cw < 2:
            return

        dw = max(1, int(self._iw * self._zoom))
        dh = max(1, int(self._ih * self._zoom))
        scaled = self._orig.resize((dw, dh), Image.BILINEAR)

        if self._sel:
            # 캔버스 전체 크기의 합성 이미지 생성
            canvas_img = Image.new("RGB", (cw, ch), (24, 24, 24))
            canvas_img.paste(scaled, (int(self._pan_x), int(self._pan_y)))

            # 선택 영역 밖을 어둡게 하는 오버레이
            overlay = Image.new("RGBA", (cw, ch), (0, 0, 0, 150))
            x0, y0, x1, y1 = _norm(self._sel)
            cx0, cy0 = self._i2c(x0, y0)
            cx1, cy1 = self._i2c(x1, y1)
            hx0 = max(0, int(cx0)); hy0 = max(0, int(cy0))
            hx1 = min(cw, int(cx1)); hy1 = min(ch, int(cy1))
            if hx1 > hx0 and hy1 > hy0:
                ImageDraw.Draw(overlay).rectangle((hx0, hy0, hx1, hy1), fill=(0, 0, 0, 0))

            result = Image.alpha_composite(canvas_img.convert("RGBA"), overlay)
            self._photo = ImageTk.PhotoImage(result.convert("RGB"))
            self._canvas.delete("all")
            self._canvas.create_image(0, 0, anchor="nw", image=self._photo)
            self._draw_selection()
        else:
            self._photo = ImageTk.PhotoImage(scaled)
            self._canvas.delete("all")
            self._canvas.create_image(self._pan_x, self._pan_y, anchor="nw",
                                       image=self._photo)

    def _draw_selection(self) -> None:
        x0, y0, x1, y1 = self._sel
        lx, ty = self._i2c(x0, y0)
        rx, by = self._i2c(x1, y1)
        SC = self._SEL_COLOR

        # 선택 사각형
        self._canvas.create_rectangle(lx, ty, rx, by, outline=SC, width=2)

        # 좌표 레이블
        nx = x0 / self._iw;  ny = y0 / self._ih
        nw = (x1 - x0) / self._iw;  nh = (y1 - y0) / self._ih
        txt = f"({nx:.4f}, {ny:.4f}, {nw:.4f}, {nh:.4f})"
        ly  = ty - 14 if ty > 18 else by + 4
        self._canvas.create_text(
            (lx + rx) / 2, ly, text=txt,
            fill=SC, font=("Courier", 10, "bold"))

    def _handles_canvas(self) -> dict[str, tuple[float, float]]:
        if not self._sel:
            return {}
        x0, y0, x1, y1 = self._sel
        lx, ty = self._i2c(x0, y0)
        rx, by = self._i2c(x1, y1)
        mx, my = (lx + rx) / 2, (ty + by) / 2
        return {
            "NW": (lx, ty), "N": (mx, ty), "NE": (rx, ty),
            "W":  (lx, my),               "E":  (rx, my),
            "SW": (lx, by), "S": (mx, by), "SE": (rx, by),
        }

    # ── 히트 테스트 ──────────────────────────────────────────────────────────

    def _hit_handle(self, cx: float, cy: float) -> str | None:
        HH = self._HS_HIT
        for name, (hx, hy) in self._handles_canvas().items():
            if abs(cx - hx) <= HH and abs(cy - hy) <= HH:
                return name
        return None

    def _hit_sel(self, cx: float, cy: float) -> bool:
        if not self._sel:
            return False
        x0, y0, x1, y1 = self._sel
        lx, ty = self._i2c(x0, y0)
        rx, by = self._i2c(x1, y1)
        return lx <= cx <= rx and ty <= cy <= by

    # ── 좌클릭 ───────────────────────────────────────────────────────────────

    def _on_lpress(self, event: tk.Event) -> None:
        cx, cy = event.x, event.y

        if self._space:
            self._space_drag = True
            self._mode  = "idle"
            self._drag0 = (cx, cy)
            self._pan0  = (self._pan_x, self._pan_y)
            self._canvas.config(cursor="fleur")
            return

        handle = self._hit_handle(cx, cy)
        if handle:
            self._mode   = "resizing"
            self._handle = handle
            self._sel0   = self._sel
            return

        if self._hit_sel(cx, cy):
            self._mode  = "moving"
            self._drag0 = (cx, cy)
            self._sel0  = self._sel
            return

        # 새 선택
        ix, iy = self._clamp(*self._c2i(cx, cy))
        self._sel   = (ix, iy, ix, iy)
        self._mode  = "selecting"
        self._drag0 = (cx, cy)
        self._render()

    def _on_ldrag(self, event: tk.Event) -> None:
        cx, cy = event.x, event.y

        if self._space_drag:
            dx = cx - self._drag0[0]
            dy = cy - self._drag0[1]
            self._pan_x = self._pan0[0] + dx
            self._pan_y = self._pan0[1] + dy
            self._render()
            return

        if self._mode == "selecting":
            x0, y0, _, _ = self._sel
            ix, iy = self._clamp(*self._c2i(cx, cy))
            self._sel = (x0, y0, ix, iy)
            self._render()

        elif self._mode == "moving":
            dx = (cx - self._drag0[0]) / self._zoom
            dy = (cy - self._drag0[1]) / self._zoom
            x0, y0, x1, y1 = self._sel0
            w, h = x1 - x0, y1 - y0
            nx0 = max(0.0, min(self._iw - w, x0 + dx))
            ny0 = max(0.0, min(self._ih - h, y0 + dy))
            self._sel = (nx0, ny0, nx0 + w, ny0 + h)
            self._render()

        elif self._mode == "resizing":
            ix, iy = self._clamp(*self._c2i(cx, cy))
            x0, y0, x1, y1 = self._sel0
            h = self._handle
            if "N" in h: y0 = iy
            if "S" in h: y1 = iy
            if "W" in h: x0 = ix
            if "E" in h: x1 = ix
            self._sel = (x0, y0, x1, y1)
            self._render()

    def _on_lrelease(self, event: tk.Event) -> None:
        if self._space_drag:
            self._space_drag = False
            self._update_cursor(event.x, event.y)
            return

        if self._mode in ("selecting", "moving", "resizing"):
            self._finalize_sel()

        self._mode   = "idle"
        self._handle = None
        self._sel0   = None
        self._update_cursor(event.x, event.y)

    # ── 가운데 버튼 (패닝) ────────────────────────────────────────────────────

    def _on_mpress(self, event: tk.Event) -> None:
        self._mid_pan  = True
        self._mid_drg0 = (event.x, event.y)
        self._mid_pan0 = (self._pan_x, self._pan_y)
        self._canvas.config(cursor="fleur")

    def _on_mdrag(self, event: tk.Event) -> None:
        if not self._mid_pan:
            return
        dx = event.x - self._mid_drg0[0]
        dy = event.y - self._mid_drg0[1]
        self._pan_x = self._mid_pan0[0] + dx
        self._pan_y = self._mid_pan0[1] + dy
        self._render()

    def _on_mrelease(self, event: tk.Event) -> None:
        self._mid_pan = False
        self._update_cursor(event.x, event.y)

    # ── 휠 줌 ────────────────────────────────────────────────────────────────

    def _on_wheel(self, event: tk.Event) -> None:
        factor  = 1.15 if event.delta > 0 else (1 / 1.15)
        new_z   = max(0.05, min(20.0, self._zoom * factor))
        ratio   = new_z / self._zoom
        self._pan_x = event.x - ratio * (event.x - self._pan_x)
        self._pan_y = event.y - ratio * (event.y - self._pan_y)
        self._zoom  = new_z
        self._render()

    # ── 커서 / 모션 ──────────────────────────────────────────────────────────

    def _update_cursor(self, cx: float, cy: float) -> None:
        if self._space or self._mid_pan:
            self._canvas.config(cursor="fleur")
            return
        h = self._hit_handle(cx, cy)
        if h:
            self._canvas.config(cursor=self._HANDLE_CURSORS.get(h, "sizing"))
        elif self._hit_sel(cx, cy):
            self._canvas.config(cursor="fleur")
        else:
            self._canvas.config(cursor="crosshair")

    def _on_motion(self, event: tk.Event) -> None:
        cx, cy = event.x, event.y
        if self._mode == "idle" and not self._space_drag:
            self._update_cursor(cx, cy)

        ix, iy = self._c2i(cx, cy)
        nx = max(0.0, min(1.0, ix / self._iw))
        ny = max(0.0, min(1.0, iy / self._ih))

        sel_part = ""
        if self._sel:
            x0, y0, x1, y1 = _norm(self._sel)
            sel_part = (f"  │  선택: ({x0/self._iw:.4f}, {y0/self._ih:.4f}, "
                        f"{(x1-x0)/self._iw:.4f}, {(y1-y0)/self._ih:.4f})")

        self._status.set(
            f"커서: ({nx:.4f}, {ny:.4f})  Zoom:{self._zoom:.2f}x{sel_part}"
        )

    # ── Space 키 ─────────────────────────────────────────────────────────────

    def _spc_down(self, _event: tk.Event) -> None:  # noqa: N802
        if not self._space:
            self._space = True
            self._canvas.config(cursor="fleur")

    def _spc_up(self, _event: tk.Event) -> None:  # noqa: N802
        self._reset_space()

    def _reset_space(self) -> None:
        self._space      = False
        self._space_drag = False
        if self._mode == "idle":
            self._canvas.config(cursor="crosshair")

    # ── 선택 확정 / 출력 ─────────────────────────────────────────────────────

    def _finalize_sel(self) -> None:
        if not self._sel:
            return
        x0, y0, x1, y1 = _norm(self._sel)
        if x1 - x0 < 1 or y1 - y0 < 1:
            self._sel = None
            self._render()
            return
        self._sel = (x0, y0, x1, y1)

        nx = x0 / self._iw;  ny = y0 / self._ih
        nw = (x1 - x0) / self._iw;  nh = (y1 - y0) / self._ih
        txt = f"({nx:.4f}, {ny:.4f}, {nw:.4f}, {nh:.4f})"

        self.clipboard_clear()
        self.clipboard_append(txt)
        self._status.set(f"복사됨 → {txt}")
        self._render()

    # ── 창 리사이즈 ──────────────────────────────────────────────────────────

    def _on_resize(self, event: tk.Event) -> None:
        if event.widget is self:
            if self._resize_job:
                self.after_cancel(self._resize_job)
            self._resize_job = self.after(80, self._render)


# ── 유틸 ─────────────────────────────────────────────────────────────────────

def _norm(sel: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    x0, y0, x1, y1 = sel
    return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)


# ── 컨트롤러 창 ──────────────────────────────────────────────────────────────

class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("좌표 추출기")
        self.resizable(False, False)
        self.attributes("-topmost", True)

        tk.Label(self, text=f"F10  →  {WINDOW_NAME} 캡처",
                 font=("", 11), padx=20, pady=10).pack()
        tk.Label(self,
                 text="드래그: 선택  │  Space+드래그: 패닝  │  휠: 확대  │  P: 재캡처",
                 font=("", 9), fg="gray", pady=4).pack()

        self._viewer: CaptureViewer | None = None
        self._listener = kb.Listener(on_press=self._on_key)
        self._listener.daemon = True
        self._listener.start()
        self.protocol("WM_DELETE_WINDOW", self._quit)

    def _on_key(self, key: kb.Key) -> None:
        if key == CAPTURE_KEY:
            self.after(0, self._do_capture)

    def _do_capture(self) -> None:
        img = capture_ba()
        if img is None:
            messagebox.showerror("오류", f"'{WINDOW_NAME}' 창을 찾을 수 없습니다.")
            return
        if self._viewer and self._viewer.winfo_exists():
            self._viewer.destroy()
        self._viewer = CaptureViewer(self, img, on_recapture=self._do_capture)

    def _quit(self) -> None:
        self._listener.stop()
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
