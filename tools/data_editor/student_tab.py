"""학생 추가·편집 탭.

레이아웃:
  좌측: 학생 목록 (Listbox + 검색)
  우측: 편집 폼 (스크롤 가능)
    - 기본 정보 (PathName, DevName, Name, School, Equipment×3, WeaponType 등)
    - EX 스킬 오파츠 그리드
    - 스킬 오파츠 그리드
    - Gear 섹션
    - ETC 모드: 레벨별 자유 아이템 입력
"""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from . import loader
from .builder import ETCStudentInputs, NormalStudentInputs, build_student
from .rules import (
    ETC_PATH_NAMES,
    ETC_SCHOOLS,
    EX_SKILL_OPAQUE_TIERS,
    EQUIPMENT_SLOTS,
    OPAQUE_BASE_IDS,
    OPAQUE_LABEL_MAP,

    SCHOOLS,
    SKILL_OPAQUE_TIERS,
    WEAPON_STAT_LEVEL_UP_TYPES,
    WEAPON_TYPES,
)

if TYPE_CHECKING:
    from .app import App

# 오파츠 드롭다운 레이블: "네브라 디스크 (100)" 형식
_OPAQUE_LABELS = [f"{OPAQUE_LABEL_MAP[b]} ({b})" for b in OPAQUE_BASE_IDS]
_OPAQUE_NONE   = "─ 없음 ─"


def _opaque_label(base: int) -> str:
    return f"{OPAQUE_LABEL_MAP[base]} ({base})"


def _parse_opaque_base(label: str) -> int | None:
    """드롭다운 레이블 → base ID. '─ 없음 ─'이면 None."""
    if label == _OPAQUE_NONE:
        return None
    try:
        return int(label.split("(")[-1].rstrip(")"))
    except ValueError:
        return None


# ── 오파츠 수량 그리드 ────────────────────────────────────────────────────────

class SimpleOpaqueGrid(ttk.LabelFrame):
    """레벨당 Main 수량 1개 + Sub 수량 1개 입력하는 단순 그리드.

    tier_pattern: {level: {"main": [tier_idx], "sub": [tier_idx]}}
    각 레벨은 main 최대 1티어, sub 최대 1티어만 사용.
    """

    _TIER_NAMES = ["하급", "일반", "상급", "최상급"]

    def __init__(
        self,
        parent: tk.Widget,
        title: str,
        levels: list[int],
        tier_pattern: dict[int, dict[str, list[int]]],
    ) -> None:
        super().__init__(parent, text=title, style="Bold.TLabelframe")
        self._levels  = levels
        self._pattern = tier_pattern
        self._entries: dict[tuple[int, str], tk.Entry] = {}  # (level, "main"|"sub")
        self._build()

    def _build(self) -> None:
        tk.Label(self, text="레벨", width=14, relief="groove").grid(
            row=0, column=0, sticky="nsew")
        tk.Label(self, text="Main 수량", width=9, relief="groove").grid(
            row=0, column=1, sticky="nsew")
        tk.Label(self, text="Sub 수량", width=9, relief="groove").grid(
            row=0, column=2, sticky="nsew")

        for row_i, lv in enumerate(self._levels, start=1):
            pat = self._pattern.get(lv, {"main": [], "sub": []})
            main_tiers = pat["main"]
            sub_tiers  = pat["sub"]

            main_label = self._TIER_NAMES[main_tiers[0]] if main_tiers else "─"
            sub_label  = self._TIER_NAMES[sub_tiers[0]]  if sub_tiers  else "─"
            tk.Label(self, text=f"L{lv}  {main_label} / {sub_label}",
                     width=14, relief="groove", anchor="w").grid(
                row=row_i, column=0, sticky="nsew")

            for col, (kind, has_tier) in enumerate(
                [("main", bool(main_tiers)), ("sub", bool(sub_tiers))], start=1
            ):
                if has_tier:
                    e = tk.Entry(self, width=8, justify="center")
                    e.insert(0, "0")
                    e.grid(row=row_i, column=col, sticky="nsew", padx=1, pady=1)
                    self._entries[(lv, kind)] = e
                else:
                    tk.Label(self, text="─", width=8, bg="#d0d0d0", relief="sunken").grid(
                        row=row_i, column=col, sticky="nsew", padx=1, pady=1)

    def get_amounts(self) -> dict[str, dict[int, dict[int, int]]]:
        """{"main": {level: {tier_idx: amount}}, "sub": {...}}"""
        result: dict[str, dict[int, dict[int, int]]] = {"main": {}, "sub": {}}
        for (lv, kind), entry in self._entries.items():
            tiers = self._pattern.get(lv, {}).get(kind, [])
            if tiers:
                result[kind].setdefault(lv, {})[tiers[0]] = int(entry.get() or 0)
        return result

    def set_amounts(self, main: dict[int, dict[int, int]], sub: dict[int, dict[int, int]]) -> None:
        for (lv, kind), entry in self._entries.items():
            src   = main if kind == "main" else sub
            tiers = self._pattern.get(lv, {}).get(kind, [])
            val   = src.get(lv, {}).get(tiers[0], 0) if tiers else 0
            entry.delete(0, tk.END)
            entry.insert(0, str(val))

    def clear(self) -> None:
        for entry in self._entries.values():
            entry.delete(0, tk.END)
            entry.insert(0, "0")


# ── ETC 레벨 행 편집기 ────────────────────────────────────────────────────────

class ETCLevelEditor(ttk.LabelFrame):
    """ETC 학원용: 레벨별 자유 아이템 입력 (ID + 이름 + 수량)."""

    MAX_LEVELS = 9   # SkillMaterials 최대 레벨 수 (L2~L10)

    def __init__(self, parent: tk.Widget, title: str, n_levels: int) -> None:
        super().__init__(parent, text=title, style="Bold.TLabelframe")
        self._n = n_levels
        self._id_map: dict[int, str] = {}
        # _rows[level_idx][item_idx] = (id_var, name_var, amt_var)
        self._rows: list[list[tuple[tk.StringVar, tk.StringVar, tk.StringVar]]] = []
        self._frames: list[tk.Frame] = []
        self._build()

    def _build(self) -> None:
        for li in range(self._n):
            lv = li + 2
            hdr = tk.Label(self, text=f"L{lv}", font=("", 9, "bold"))
            hdr.grid(row=li * 2, column=0, sticky="w", padx=4, pady=(4, 0))

            frame = tk.Frame(self)
            frame.grid(row=li * 2 + 1, column=0, sticky="ew", padx=8, pady=2)
            self._frames.append(frame)
            self._rows.append([])

            btn = tk.Button(frame, text="+ 아이템 추가",
                            command=lambda f=frame, ri=li: self._add_item_row(f, ri))
            btn.pack(anchor="w")

    def _add_item_row(
        self,
        frame: tk.Frame,
        row_idx: int,
        id_val: str = "",
        name_val: str = "",
        amt_val: str = "0",
    ) -> None:
        row_frame = tk.Frame(frame)
        row_frame.pack(anchor="w", fill="x")

        id_var   = tk.StringVar(value=id_val)
        name_var = tk.StringVar(value=name_val)
        amt_var  = tk.StringVar(value=amt_val)

        def _on_id_change(*_):
            try:
                iid = int(id_var.get())
                looked_up = self._id_map.get(iid)
                if looked_up:
                    name_var.set(looked_up)
            except ValueError:
                pass

        tk.Label(row_frame, text="ID:").pack(side="left")
        id_entry = tk.Entry(row_frame, textvariable=id_var, width=7)
        id_entry.pack(side="left", padx=2)
        id_entry.bind("<FocusOut>", _on_id_change)
        tk.Label(row_frame, text="이름:").pack(side="left")
        tk.Entry(row_frame, textvariable=name_var, width=20).pack(side="left", padx=2)
        tk.Label(row_frame, text="수량:").pack(side="left")
        tk.Entry(row_frame, textvariable=amt_var, width=6).pack(side="left", padx=2)

        item_tuple = (id_var, name_var, amt_var)
        self._rows[row_idx].append(item_tuple)

        del_btn = tk.Button(row_frame, text="✕",
                            command=lambda f=row_frame, t=item_tuple, ri=row_idx: self._del_row(f, t, ri))
        del_btn.pack(side="left", padx=2)

    def _del_row(self, frame: tk.Frame, item_tuple: tuple, row_idx: int) -> None:
        frame.destroy()
        self._rows[row_idx].remove(item_tuple)

    def get_raw(self) -> list[list[dict]]:
        result = []
        for level_rows in self._rows:
            level_items = []
            for id_var, name_var, amt_var in level_rows:
                try:
                    item_id = int(id_var.get()) if id_var.get().strip() else None
                except ValueError:
                    item_id = None
                level_items.append({
                    "id":     item_id,
                    "name":   name_var.get().strip() or None,
                    "amount": int(amt_var.get() or 0),
                })
            result.append(level_items)
        return result

    def set_raw(self, data: list[list[dict]], id_map: dict[int, str] | None = None) -> None:
        if id_map is not None:
            self._id_map = id_map
        self.clear()
        for li, level_items in enumerate(data):
            if li >= self._n:
                break
            for item in level_items:
                iid = item.get("id")
                # id_map에서 이름을 우선 조회하고, 없으면 JSON 저장값 사용
                name = (self._id_map.get(iid) if iid and self._id_map else None) \
                       or item.get("name") or ""
                self._add_item_row(
                    self._frames[li], li,
                    id_val=str(iid) if iid is not None else "",
                    name_val=name,
                    amt_val=str(item.get("amount", 0)),
                )

    def clear(self) -> None:
        for li, frame in enumerate(self._frames):
            for widget in frame.winfo_children():
                # "버튼 하나(+ 아이템 추가)"만 남기고 나머지 삭제
                if isinstance(widget, tk.Button):
                    continue
                widget.destroy()
            self._rows[li].clear()


# ── 학생 탭 ──────────────────────────────────────────────────────────────────

class StudentTab(tk.Frame):
    def __init__(self, parent: tk.Widget, app: "App") -> None:
        super().__init__(parent)
        self._app = app
        self._current_path: str | None = None  # 현재 편집 중인 PathName

        self._build_layout()
        self.refresh_list()

    # ── 레이아웃 ──────────────────────────────────────────────────────────────

    def _build_layout(self) -> None:
        # 좌측 목록 패널
        left = tk.Frame(self, width=200)
        left.pack(side="left", fill="y", padx=(4, 0), pady=4)
        left.pack_propagate(False)

        tk.Label(left, text="학생 목록").pack(anchor="w")

        search_var = tk.StringVar()
        search_var.trace_add("write", lambda *_: self._filter_list(search_var.get()))
        tk.Entry(left, textvariable=search_var).pack(fill="x", padx=2)

        list_frame = tk.Frame(left)
        list_frame.pack(fill="both", expand=True, pady=4)
        sb = tk.Scrollbar(list_frame)
        sb.pack(side="right", fill="y")
        self._listbox = tk.Listbox(list_frame, yscrollcommand=sb.set, exportselection=False)
        self._listbox.pack(side="left", fill="both", expand=True)
        sb.config(command=self._listbox.yview)
        self._listbox.bind("<<ListboxSelect>>", self._on_select)

        btn_frame = tk.Frame(left)
        btn_frame.pack(fill="x")
        tk.Button(btn_frame, text="새 학생", command=self._new_student).pack(side="left", padx=2)
        tk.Button(btn_frame, text="삭제",    command=self._delete_student).pack(side="left", padx=2)

        # 우측 폼 패널 (스크롤)
        right = tk.Frame(self)
        right.pack(side="left", fill="both", expand=True, padx=4, pady=4)

        canvas = tk.Canvas(right)
        vsb    = ttk.Scrollbar(right, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        self._form_frame = tk.Frame(canvas)
        self._form_win = canvas.create_window((0, 0), window=self._form_frame, anchor="nw")
        self._form_frame.bind("<Configure>",
                              lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>",
                    lambda e: canvas.itemconfig(self._form_win, width=e.width))

        # 마우스 휠 스크롤 (캔버스 위에 있을 때만)
        def _on_enter(_e): canvas.bind_all("<MouseWheel>",
                           lambda e: canvas.yview_scroll(-1 * (e.delta // 120), "units"))
        def _on_leave(_e): canvas.unbind_all("<MouseWheel>")
        canvas.bind("<Enter>", _on_enter)
        canvas.bind("<Leave>", _on_leave)
        self._form_frame.bind("<Enter>", _on_enter)
        self._form_frame.bind("<Leave>", _on_leave)

        self._canvas = canvas
        self._build_form()

    def _build_form(self) -> None:
        f = self._form_frame

        style = ttk.Style()
        style.configure("Bold.TLabelframe.Label", font=("", 10, "bold"))
        style.configure("Bold.TLabelframe", font=("", 10, "bold"))

        # ── 기본 정보 ──
        basic = ttk.LabelFrame(f, text="기본 정보", style="Bold.TLabelframe")
        basic.pack(fill="x", padx=4, pady=4)

        fields = [
            ("PathName",  "PathName (영문)"),
            ("DevName",   "DevName (영문)"),
            ("Name",      "Name (한글)"),
        ]
        self._basic_vars: dict[str, tk.StringVar] = {}
        for i, (key, label) in enumerate(fields):
            tk.Label(basic, text=label, width=18, anchor="e").grid(row=i, column=0, padx=4, pady=2)
            var = tk.StringVar()
            tk.Entry(basic, textvariable=var, width=30).grid(row=i, column=1, sticky="w", padx=4)
            self._basic_vars[key] = var

        # School
        row = len(fields)
        tk.Label(basic, text="School", width=18, anchor="e").grid(row=row, column=0, padx=4, pady=2)
        self._school_var = tk.StringVar(value=SCHOOLS[0])
        school_cb = ttk.Combobox(basic, textvariable=self._school_var,
                                 values=SCHOOLS, state="readonly", width=20)
        school_cb.grid(row=row, column=1, sticky="w", padx=4)
        school_cb.bind("<<ComboboxSelected>>", self._on_school_change)

        # Equipment × 3
        row += 1
        tk.Label(basic, text="Equipment (3슬롯)", width=18, anchor="e").grid(
            row=row, column=0, padx=4, pady=2)
        eq_frame = tk.Frame(basic)
        eq_frame.grid(row=row, column=1, sticky="w", padx=4)
        self._eq_vars = [tk.StringVar(value=EQUIPMENT_SLOTS[0]) for _ in range(3)]
        for ev in self._eq_vars:
            ttk.Combobox(eq_frame, textvariable=ev,
                         values=EQUIPMENT_SLOTS, state="readonly", width=12).pack(side="left", padx=2)

        # WeaponType
        row += 1
        tk.Label(basic, text="WeaponType", width=18, anchor="e").grid(row=row, column=0, padx=4, pady=2)
        self._weapon_type_var = tk.StringVar(value=WEAPON_TYPES[0])
        ttk.Combobox(basic, textvariable=self._weapon_type_var,
                     values=WEAPON_TYPES, state="readonly", width=10).grid(
            row=row, column=1, sticky="w", padx=4)

        # WeaponStatLevelUpType
        row += 1
        tk.Label(basic, text="StatLevelUpType", width=18, anchor="e").grid(row=row, column=0, padx=4, pady=2)
        self._stat_type_var = tk.StringVar(value=WEAPON_STAT_LEVEL_UP_TYPES[0])
        ttk.Combobox(basic, textvariable=self._stat_type_var,
                     values=WEAPON_STAT_LEVEL_UP_TYPES, state="readonly", width=14).grid(
            row=row, column=1, sticky="w", padx=4)

        # ── 저장 버튼 ──
        btn_row = tk.Frame(f)
        btn_row.pack(fill="x", padx=4, pady=8)
        tk.Button(btn_row, text="저장", width=12, bg="#4caf50", fg="white",
                  command=self._save).pack(side="left", padx=4)
        tk.Button(btn_row, text="초기화", width=10,
                  command=self._clear_form).pack(side="left", padx=4)

        # ── 오파츠 세트 (EX·스킬 공통) ── 일반 학원용 ──
        self._opaque_section = ttk.LabelFrame(f, text="오파츠 세트 (EX·스킬 공통)", style="Bold.TLabelframe")
        self._opaque_section.pack(fill="x", padx=4, pady=4)
        self._build_opaque_section()

        # ── EX 스킬 수량 ── 일반 학원용 ──
        self._ex_section = tk.Frame(f)
        self._ex_section.pack(fill="x", padx=4, pady=4)
        self._build_ex_section()

        # ── 스킬 수량 ── 일반 학원용 ──
        self._sk_section = tk.Frame(f)
        self._sk_section.pack(fill="x", padx=4, pady=4)
        self._build_sk_section()

        # ── Gear ── 일반 학원용 ──
        self._gear_section = ttk.LabelFrame(f, text="Gear (전용 애용품)", style="Bold.TLabelframe")
        self._gear_section.pack(fill="x", padx=4, pady=4)
        self._build_gear_section()

        # ── ETC 모드 ──
        self._etc_section = tk.Frame(f)
        self._etc_section.pack(fill="x", padx=4, pady=4)
        self._build_etc_section()

        self._on_school_change()  # 초기 모드 설정

    def _build_opaque_section(self) -> None:
        s = self._opaque_section
        row_f = tk.Frame(s)
        row_f.pack(anchor="w", padx=4, pady=2)
        tk.Label(row_f, text="메인 세트:").pack(side="left")
        self._opaque_main_var = tk.StringVar(value=_OPAQUE_NONE)
        ttk.Combobox(row_f, textvariable=self._opaque_main_var,
                     values=[_OPAQUE_NONE] + _OPAQUE_LABELS,
                     state="readonly", width=25).pack(side="left", padx=4)

        row_f2 = tk.Frame(s)
        row_f2.pack(anchor="w", padx=4, pady=2)
        tk.Label(row_f2, text="서브 세트:").pack(side="left")
        self._opaque_sub_var = tk.StringVar(value=_OPAQUE_NONE)
        ttk.Combobox(row_f2, textvariable=self._opaque_sub_var,
                     values=[_OPAQUE_NONE] + _OPAQUE_LABELS,
                     state="readonly", width=25).pack(side="left", padx=4)

    def _build_ex_section(self) -> None:
        lf = ttk.LabelFrame(self._ex_section, text="EX 스킬 오파츠 수량", style="Bold.TLabelframe")
        lf.pack(fill="x")
        self._ex_grid = SimpleOpaqueGrid(lf, "수량 입력", list(range(2, 6)), EX_SKILL_OPAQUE_TIERS)
        self._ex_grid.pack(fill="x", padx=4, pady=4)

    def _build_sk_section(self) -> None:
        lf = ttk.LabelFrame(self._sk_section, text="스킬 오파츠 수량", style="Bold.TLabelframe")
        lf.pack(fill="x")
        self._sk_grid = SimpleOpaqueGrid(lf, "수량 입력", list(range(2, 11)), SKILL_OPAQUE_TIERS)
        self._sk_grid.pack(fill="x", padx=4, pady=4)

    def _build_gear_section(self) -> None:
        g = self._gear_section

        # 전용 아이템 선택 (5xxx)
        row_f = tk.Frame(g)
        row_f.pack(anchor="w", padx=4, pady=2)
        tk.Label(row_f, text="전용 아이템:").pack(side="left")
        self._gear_item_var = tk.StringVar(value=_OPAQUE_NONE)
        self._gear_item_cb  = ttk.Combobox(row_f, textvariable=self._gear_item_var,
                                            width=35, state="readonly")
        self._gear_item_cb.pack(side="left", padx=4)
        self._refresh_gear_items_inner()

        # 수량
        amt_f = tk.Frame(g)
        amt_f.pack(anchor="w", padx=4, pady=2)
        self._gear_vars: dict[str, tk.StringVar] = {}
        for label, key in [("전용 수량:", "special"), ("T1 수량:", "t1"), ("T2 수량:", "t2")]:
            tk.Label(amt_f, text=label).pack(side="left")
            v = tk.StringVar(value="0")
            tk.Entry(amt_f, textvariable=v, width=6).pack(side="left", padx=4)
            self._gear_vars[key] = v

    def _build_etc_section(self) -> None:
        self._etc_ex_editor = ETCLevelEditor(self._etc_section, "EX 스킬 재료 (ETC)", n_levels=4)
        self._etc_ex_editor.pack(fill="x", padx=4, pady=4)
        self._etc_sk_editor = ETCLevelEditor(self._etc_section, "스킬 재료 (ETC)", n_levels=9)
        self._etc_sk_editor.pack(fill="x", padx=4, pady=4)

    # ── 학교 전환 ─────────────────────────────────────────────────────────────

    def _on_school_change(self, _event=None) -> None:
        is_etc = (self._school_var.get() in ETC_SCHOOLS
                  or getattr(self, "_current_path", None) in ETC_PATH_NAMES)
        if is_etc:
            self._opaque_section.pack_forget()
            self._ex_section.pack_forget()
            self._sk_section.pack_forget()
            self._gear_section.pack_forget()
            self._etc_section.pack(fill="x", padx=4, pady=4)
        else:
            self._etc_section.pack_forget()
            self._opaque_section.pack(fill="x", padx=4, pady=4)
            self._ex_section.pack(fill="x", padx=4, pady=4)
            self._sk_section.pack(fill="x", padx=4, pady=4)
            self._gear_section.pack(fill="x", padx=4, pady=4)

    # ── 목록 ─────────────────────────────────────────────────────────────────

    def refresh_list(self) -> None:
        self._filter_list("")

    def _filter_list(self, query: str) -> None:
        self._listbox.delete(0, tk.END)
        q = query.strip().lower()
        for s in self._app.students:
            name = s.get("Name", "")
            path = s.get("PathName", "")
            if not q or q in name.lower() or q in path.lower():
                self._listbox.insert(tk.END, f"{name}  [{path}]")
        self._filtered = [
            s for s in self._app.students
            if not q or q in s.get("Name", "").lower() or q in s.get("PathName", "").lower()
        ]

    def _on_select(self, _event=None) -> None:
        sel = self._listbox.curselection()
        if not sel:
            return
        student = self._filtered[sel[0]]
        self._load_student(student)
        self._canvas.yview_moveto(0)

    # ── 폼 로드 ───────────────────────────────────────────────────────────────

    def _load_student(self, s: dict) -> None:
        self._current_path = s.get("PathName")
        self._basic_vars["PathName"].set(s.get("PathName", ""))
        self._basic_vars["DevName"].set(s.get("DevName", ""))
        self._basic_vars["Name"].set(s.get("Name", ""))

        school = s.get("School", SCHOOLS[0])
        self._school_var.set(school if school in SCHOOLS else SCHOOLS[0])
        self._on_school_change()

        equip = s.get("Equipment", []) + ["", "", ""]
        for i, ev in enumerate(self._eq_vars):
            val = equip[i] if i < len(equip) else ""
            ev.set(val if val in EQUIPMENT_SLOTS else EQUIPMENT_SLOTS[0])

        self._weapon_type_var.set(s.get("WeaponType", WEAPON_TYPES[0]))
        self._stat_type_var.set(
            s.get("WeaponStatLevelUpType", WEAPON_STAT_LEVEL_UP_TYPES[0]))

        if school in ETC_SCHOOLS or self._current_path in ETC_PATH_NAMES:
            id_map = self._app.id_map
            self._etc_ex_editor.set_raw(s.get("SkillExMaterials") or [], id_map)
            self._etc_sk_editor.set_raw(s.get("SkillMaterials") or [], id_map)
            return

        # 일반 학원: EX 재료에서 오파츠 세트 감지 (EX·스킬 공통)
        ex_mats = s.get("SkillExMaterials") or []
        main_base, sub_base = self._detect_opaque_bases(
            ex_mats, EX_SKILL_OPAQUE_TIERS, list(range(2, 6)))
        self._opaque_main_var.set(_opaque_label(main_base) if main_base else _OPAQUE_NONE)
        self._opaque_sub_var.set(_opaque_label(sub_base) if sub_base else _OPAQUE_NONE)

        ex_main_amts, ex_sub_amts = self._extract_opaque_amounts(
            ex_mats, main_base, sub_base, EX_SKILL_OPAQUE_TIERS, list(range(2, 6)))
        self._ex_grid.set_amounts(ex_main_amts, ex_sub_amts)

        sk_mats = s.get("SkillMaterials") or []
        sk_main_amts, sk_sub_amts = self._extract_opaque_amounts(
            sk_mats, main_base, sub_base, SKILL_OPAQUE_TIERS, list(range(2, 11)))
        self._sk_grid.set_amounts(sk_main_amts, sk_sub_amts)

        # Gear
        gear = s.get("Gear") or {}
        tier_up = gear.get("TierUpMaterials") or []
        if tier_up and tier_up[0]:
            items = tier_up[0]
            # 전용 아이템 (5xxx)
            special = next((x for x in items if isinstance(x.get("id"), int) and 5000 <= x["id"] < 6000), None)
            if special:
                self._set_gear_item(special["id"])
                self._gear_vars["special"].set(str(special["amount"]))
            else:
                self._gear_item_var.set(_OPAQUE_NONE)
                self._gear_vars["special"].set("0")
            # T1, T2 오파츠 수량
            opaque_items = [x for x in items if isinstance(x.get("id"), int) and 100 <= x["id"] <= 299]
            opaque_items.sort(key=lambda x: x["id"])
            self._gear_vars["t1"].set(str(opaque_items[0]["amount"]) if len(opaque_items) >= 1 else "0")
            self._gear_vars["t2"].set(str(opaque_items[1]["amount"]) if len(opaque_items) >= 2 else "0")
        else:
            self._gear_item_var.set(_OPAQUE_NONE)
            self._gear_vars["special"].set("0")
            self._gear_vars["t1"].set("0")
            self._gear_vars["t2"].set("0")

    @staticmethod
    def _detect_opaque_bases(
        materials: list[list[dict]],
        tier_pattern: dict[int, dict[str, list[int]]],
        levels: list[int],
    ) -> tuple[int | None, int | None]:
        """재료 목록에서 오파츠 메인/서브 base ID를 감지.

        메인과 서브가 동일한 세트를 사용하는 경우(예: 츠바키)도 탐지합니다.
        탐지 방법: 하나의 base만 발견됐을 때, 해당 레벨의 서브 전용 티어
        (메인 패턴에 없는 티어)에 해당 base 아이템이 있으면 sub == main.
        """
        found: list[int] = []
        for row in materials:
            for item in row:
                item_id = item.get("id")
                if isinstance(item_id, int) and 100 <= item_id <= 299:
                    base = (item_id // 10) * 10
                    if base not in found:
                        found.append(base)

        main = found[0] if found else None
        if len(found) >= 2:
            return main, found[1]
        if main is None:
            return None, None

        # 하나의 base만 발견됐을 때, 서브 전용 티어에서 같은 base를 사용하는지 확인
        for li, lv in enumerate(levels):
            if li >= len(materials):
                break
            lv_pattern = tier_pattern.get(lv, {"main": [], "sub": []})
            main_tiers = set(lv_pattern["main"])
            sub_tiers  = set(lv_pattern["sub"])
            sub_only   = sub_tiers - main_tiers
            if not sub_only:
                continue
            for item in materials[li]:
                item_id = item.get("id")
                if not isinstance(item_id, int) or not (100 <= item_id <= 299):
                    continue
                if (item_id // 10) * 10 == main and (item_id - main) in sub_only:
                    return main, main  # 메인과 서브가 동일한 세트

        return main, None

    @staticmethod
    def _extract_opaque_amounts(
        materials: list[list[dict]],
        main_base: int | None,
        sub_base:  int | None,
        pattern: dict[int, dict[str, list[int]]],
        levels: list[int],
    ) -> tuple[dict[int, dict[int, int]], dict[int, dict[int, int]]]:
        """재료 목록 → {level: {tier_idx: amount}} 딕셔너리 두 개 (main, sub).

        메인/서브가 동일한 세트일 때 티어 배정 규칙:
          - 메인 전용 티어  → main
          - 서브 전용 티어  → sub
          - 양쪽 공통 티어  → sub에 배정, main은 0
            (저장 시 builder가 합산해 단일 항목으로 emit)
        """
        main_amts: dict[int, dict[int, int]] = {}
        sub_amts:  dict[int, dict[int, int]] = {}
        same_base = main_base is not None and main_base == sub_base

        for li, lv in enumerate(levels):
            if li >= len(materials):
                break
            row = materials[li]
            lv_pattern  = pattern.get(lv, {"main": [], "sub": []})
            main_tiers  = set(lv_pattern["main"])
            sub_tiers   = set(lv_pattern["sub"])

            for item in row:
                item_id = item.get("id")
                if not isinstance(item_id, int) or not (100 <= item_id <= 299):
                    continue
                base = (item_id // 10) * 10
                ti   = item_id - base
                amt  = item.get("amount", 0)

                if same_base:
                    if base != main_base:
                        continue
                    in_main = ti in main_tiers
                    in_sub  = ti in sub_tiers
                    if in_main and not in_sub:
                        main_amts.setdefault(lv, {})[ti] = amt
                    else:
                        # 서브 전용이거나 공통 티어: sub에 배정
                        sub_amts.setdefault(lv, {})[ti] = amt
                else:
                    if main_base and base == main_base:
                        main_amts.setdefault(lv, {})[ti] = amt
                    elif sub_base and base == sub_base:
                        sub_amts.setdefault(lv, {})[ti] = amt

        return main_amts, sub_amts

    def _set_gear_item(self, item_id: int) -> None:
        """Gear 전용 아이템 드롭다운을 id에 맞게 설정."""
        for val in self._gear_item_cb["values"]:
            if val == _OPAQUE_NONE:
                continue
            try:
                if int(val.split("(")[-1].rstrip(")")) == item_id:
                    self._gear_item_var.set(val)
                    return
            except ValueError:
                continue

    # ── Gear 아이템 목록 갱신 ────────────────────────────────────────────────

    def refresh_gear_items(self) -> None:
        self._refresh_gear_items_inner()

    def _refresh_gear_items_inner(self) -> None:
        gear_items = [
            item for item in self._app.names
            if isinstance(item.get("id"), int) and 5000 <= item["id"] < 6000
        ] if hasattr(self._app, "names") else []
        labels = [_OPAQUE_NONE] + [
            f"{it['name'].replace(chr(10), ' ')} ({it['id']})" for it in gear_items
        ]
        if hasattr(self, "_gear_item_cb"):
            self._gear_item_cb["values"] = labels
            if self._gear_item_var.get() not in labels:
                self._gear_item_var.set(_OPAQUE_NONE)

    # ── 저장 ─────────────────────────────────────────────────────────────────

    def _save(self) -> None:
        school = self._school_var.get()
        path_name = self._basic_vars["PathName"].get().strip()
        if not path_name:
            messagebox.showerror("오류", "PathName을 입력하세요.")
            return

        if school in ETC_SCHOOLS or path_name in ETC_PATH_NAMES:
            inp = ETCStudentInputs(
                path_name=path_name,
                dev_name=self._basic_vars["DevName"].get().strip(),
                name=self._basic_vars["Name"].get().strip(),
                school=school,
                equipment=[ev.get() for ev in self._eq_vars],
                weapon_type=self._weapon_type_var.get(),
                weapon_stat_level_up_type=self._stat_type_var.get(),
                ex_skill_raw=self._etc_ex_editor.get_raw(),
                skill_raw=self._etc_sk_editor.get_raw(),
            )
        else:
            ex_amts = self._ex_grid.get_amounts()
            sk_amts = self._sk_grid.get_amounts()

            # Gear 전용 아이템 ID 파싱
            gear_label = self._gear_item_var.get()
            gear_id: int | None = None
            if gear_label != _OPAQUE_NONE:
                try:
                    gear_id = int(gear_label.split("(")[-1].rstrip(")"))
                except ValueError:
                    pass

            opaque_main_base = _parse_opaque_base(self._opaque_main_var.get())
            opaque_sub_base  = _parse_opaque_base(self._opaque_sub_var.get())

            inp = NormalStudentInputs(
                path_name=path_name,
                dev_name=self._basic_vars["DevName"].get().strip(),
                name=self._basic_vars["Name"].get().strip(),
                school=school,
                equipment=[ev.get() for ev in self._eq_vars],
                weapon_type=self._weapon_type_var.get(),
                weapon_stat_level_up_type=self._stat_type_var.get(),
                ex_main_opaque_base=opaque_main_base,
                ex_sub_opaque_base=opaque_sub_base,
                ex_main_amounts=ex_amts["main"],
                ex_sub_amounts=ex_amts["sub"],
                sk_main_opaque_base=opaque_main_base,
                sk_sub_opaque_base=opaque_sub_base,
                sk_main_amounts=sk_amts["main"],
                sk_sub_amounts=sk_amts["sub"],
                gear_special_id=gear_id,
                gear_special_amount=int(self._gear_vars["special"].get() or 0),
                gear_t1_amount=int(self._gear_vars["t1"].get() or 0),
                gear_t2_amount=int(self._gear_vars["t2"].get() or 0),
            )

        student_dict = build_student(inp, self._app.id_map)

        students = self._app.students
        idx = loader.find_student_index(students, path_name)
        if idx >= 0:
            students[idx] = student_dict
        else:
            students.append(student_dict)

        loader.save_students(students)
        self._app.reload_students()
        messagebox.showinfo("저장 완료", f"{inp.name} 저장 완료")

    # ── 신규 / 삭제 ──────────────────────────────────────────────────────────

    def _new_student(self) -> None:
        self._current_path = None
        self._clear_form()

    def _delete_student(self) -> None:
        sel = self._listbox.curselection()
        if not sel:
            return
        student = self._filtered[sel[0]]
        name = student.get("Name", "")
        if not messagebox.askyesno("확인", f"'{name}' 학생을 삭제하시겠습니까?"):
            return
        self._app.students = [
            s for s in self._app.students
            if s.get("PathName") != student.get("PathName")
        ]
        loader.save_students(self._app.students)
        self._app.reload_students()

    def _clear_form(self) -> None:
        for v in self._basic_vars.values():
            v.set("")
        self._school_var.set(SCHOOLS[0])
        for ev in self._eq_vars:
            ev.set(EQUIPMENT_SLOTS[0])
        self._weapon_type_var.set(WEAPON_TYPES[0])
        self._stat_type_var.set(WEAPON_STAT_LEVEL_UP_TYPES[0])
        self._opaque_main_var.set(_OPAQUE_NONE)
        self._opaque_sub_var.set(_OPAQUE_NONE)
        self._ex_grid.clear()
        self._sk_grid.clear()
        for v in self._gear_vars.values():
            v.set("0")
        self._gear_item_var.set(_OPAQUE_NONE)
        self._etc_ex_editor.clear()
        self._etc_sk_editor.clear()
        self._on_school_change()
