from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np
import pygetwindow as gw
from pynput import mouse
from windows_capture import Frame, InternalCaptureControl, WindowsCapture

from .config import (
    WINDOW_NAME, TASKBAR_H,
    REGIONS as _REGIONS,
    GRID_X, GRID_Y,
    CLICK_DELAY, CAPTURE_DELAY,
    SCROLL_RATIO, SCROLL_STEP, SCROLL_STEP_DT,
    PRE_SCROLL_DT, POST_SCROLL_DT,
)


@dataclass
class FrameBuffer:
    category:     np.ndarray
    item_name:    np.ndarray
    item_amount:  np.ndarray
    equip_name:   np.ndarray
    equip_amount: np.ndarray
    icon_item:    np.ndarray | None = None  # 아이템 아이콘 매칭용
    icon_equip:   np.ndarray | None = None  # 장비 아이콘 매칭용


class CaptureSession:
    """WindowsCapture 객체를 한 번만 생성하고 반복 캡처에 재사용."""

    def __init__(self, window_name: str = WINDOW_NAME) -> None:
        self._pending = False
        self._queue: list[FrameBuffer] = []

        self._wc = WindowsCapture(
            cursor_capture=None,
            draw_border=None,
            monitor_index=None,
            window_name=window_name,
        )

        @self._wc.event
        def on_frame_arrived(frame: Frame, ctrl: InternalCaptureControl) -> None:
            if not self._pending:
                return
            self._pending = False

            w = frame.width
            h = frame.height - TASKBAR_H

            def crop(nx: float, ny: float, nw: float, nh: float) -> np.ndarray:
                cx = int(w * nx)
                cy = int(h * ny) + TASKBAR_H
                cw = min(w - cx, int(w * nw) + 1)
                ch = min(h + TASKBAR_H - cy, int(h * nh) + 1)
                return frame.crop(cx, cy, cx + cw, cy + ch).frame_buffer.copy()

            buf = FrameBuffer(
                category=crop(*_REGIONS["category"]),
                item_name=crop(*_REGIONS["item_name"]),
                item_amount=crop(*_REGIONS["item_amount"]),
                equip_name=crop(*_REGIONS["equip_name"]),
                equip_amount=crop(*_REGIONS["equip_amount"]),
                icon_item=crop(*_REGIONS["icon_item"]),
                icon_equip=crop(*_REGIONS["icon_equip"]),
            )
            self._queue.append(buf)
            ctrl.stop()

        @self._wc.event
        def on_closed() -> None:
            pass

    def capture_one(self) -> None:
        """프레임 1장을 블로킹 방식으로 캡처해 큐에 추가."""
        self._pending = True
        self._wc.start_free_threaded().wait()

    def pop_frames(self) -> list[FrameBuffer]:
        """누적된 프레임 전체 반환 후 큐 초기화."""
        frames = self._queue.copy()
        self._queue.clear()
        return frames


class MouseAutomation:
    """마우스 클릭 그리드 순회 및 드래그 스크롤."""

    def __init__(self, window_title: str = WINDOW_NAME) -> None:
        self._title = window_title
        self._mc = mouse.Controller()

    def _get_rect(self) -> tuple[int, int, int, int]:
        """(left, top, width, height) — 타이틀바 보정 포함."""
        windows = gw.getWindowsWithTitle(self._title)
        if not windows:
            raise RuntimeError(f"창을 찾을 수 없습니다: '{self._title}'")
        win = windows[0]
        return win.left, win.top + TASKBAR_H, win.width, win.height - TASKBAR_H

    def click_grid(self, session: CaptureSession) -> None:
        """5×5 그리드를 순회하며 클릭 + 캡처."""
        left, top, w, h = self._get_rect()
        for gy in GRID_Y:
            for gx in GRID_X:
                px = left + int(w * gx)
                py = top  + int(h * gy)
                self._mc.position = (px, py)
                time.sleep(CLICK_DELAY)
                self._mc.click(mouse.Button.left, 1)
                time.sleep(CAPTURE_DELAY)
                session.capture_one()

    def scroll_down(self) -> None:
        """아이템 목록을 아래로 한 페이지 스크롤 (위쪽으로 드래그)."""
        left, top, w, h = self._get_rect()
        sx = left + int(w * 0.75)
        sy = top  + int(h * 0.55)

        self._mc.position = (sx, sy)
        time.sleep(PRE_SCROLL_DT)
        self._mc.press(mouse.Button.left)
        time.sleep(0.05)

        scroll_px = int(h * SCROLL_RATIO)
        moved = 0
        while moved < scroll_px:
            dy = min(SCROLL_STEP, scroll_px - moved)
            self._mc.move(0, -dy)
            moved += dy
            time.sleep(SCROLL_STEP_DT)

        time.sleep(POST_SCROLL_DT)
        self._mc.release(mouse.Button.left)
        time.sleep(POST_SCROLL_DT)

    def run_scan_pass(self, session: CaptureSession) -> None:
        """그리드 클릭 스캔 1회 + 스크롤 1회."""
        self.click_grid(session)
        self.scroll_down()
