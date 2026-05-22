"""아이템 추가·편집 탭 (names.json 관리).

names.json 항목 구조: {"id": int, "name": str, "category": str, "subcategory": str}
"""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from . import loader

if TYPE_CHECKING:
    from .app import App

_CATEGORIES = ["아이템", "장비"]


class ItemTab(tk.Frame):
    def __init__(self, parent: tk.Widget, app: "App") -> None:
        super().__init__(parent)
        self._app = app
        self._filtered: list[dict] = []
        self._current_idx: int | None = None   # names 리스트에서의 인덱스

        self._build_layout()
        self.refresh_list()

    # ── 레이아웃 ──────────────────────────────────────────────────────────────

    def _build_layout(self) -> None:
        # 좌측: 목록 패널
        left = tk.Frame(self, width=280)
        left.pack(side="left", fill="y", padx=(4, 0), pady=4)
        left.pack_propagate(False)

        tk.Label(left, text="아이템 목록").pack(anchor="w")

        # 검색
        search_frame = tk.Frame(left)
        search_frame.pack(fill="x", padx=2)
        self._search_var = tk.StringVar()
        self._search_var.trace_add("write", lambda *_: self.refresh_list())
        tk.Entry(left, textvariable=self._search_var).pack(fill="x", padx=2)

        # 카테고리 필터
        filter_frame = tk.Frame(left)
        filter_frame.pack(fill="x", padx=2, pady=2)
        tk.Label(filter_frame, text="카테고리:").pack(side="left")
        self._cat_filter_var = tk.StringVar(value="전체")
        ttk.Combobox(filter_frame, textvariable=self._cat_filter_var,
                     values=["전체"] + _CATEGORIES, state="readonly", width=8).pack(side="left", padx=2)
        self._cat_filter_var.trace_add("write", lambda *_: self.refresh_list())

        # 목록
        list_frame = tk.Frame(left)
        list_frame.pack(fill="both", expand=True, pady=4)
        sb = tk.Scrollbar(list_frame)
        sb.pack(side="right", fill="y")
        self._listbox = tk.Listbox(list_frame, yscrollcommand=sb.set, exportselection=False, width=35)
        self._listbox.pack(side="left", fill="both", expand=True)
        sb.config(command=self._listbox.yview)
        self._listbox.bind("<<ListboxSelect>>", self._on_select)

        self._count_var = tk.StringVar()
        tk.Label(left, text="", textvariable=self._count_var).pack(anchor="w", padx=2)

        # 목록 하단 버튼
        btn_frame = tk.Frame(left)
        btn_frame.pack(fill="x")
        tk.Button(btn_frame, text="새 항목",  command=self._new_item).pack(side="left", padx=2)
        tk.Button(btn_frame, text="삭제",     command=self._delete_item).pack(side="left", padx=2)

        # 우측: 편집 폼
        right = ttk.LabelFrame(self, text="아이템 편집")
        right.pack(side="left", fill="both", expand=True, padx=8, pady=4)

        fields = [
            ("id",          "ID (정수)",    6),
            ("name",        "이름",         30),
            ("category",    "카테고리",     10),
            ("subcategory", "서브카테고리", 20),
        ]
        self._vars: dict[str, tk.StringVar] = {}
        for row_i, (key, label, width) in enumerate(fields):
            tk.Label(right, text=label, width=14, anchor="e").grid(
                row=row_i, column=0, padx=6, pady=4, sticky="e")
            var = tk.StringVar()
            if key == "category":
                cb = ttk.Combobox(right, textvariable=var, values=_CATEGORIES,
                                  state="readonly", width=width)
                cb.grid(row=row_i, column=1, sticky="w", padx=4)
            else:
                tk.Entry(right, textvariable=var, width=width).grid(
                    row=row_i, column=1, sticky="w", padx=4)
            self._vars[key] = var

        # 저장 버튼
        row_i += 1
        btn_save_frame = tk.Frame(right)
        btn_save_frame.grid(row=row_i, column=0, columnspan=2, pady=10)
        tk.Button(btn_save_frame, text="저장", width=12, bg="#4caf50", fg="white",
                  command=self._save).pack(side="left", padx=4)
        tk.Button(btn_save_frame, text="초기화", width=10,
                  command=self._clear_form).pack(side="left", padx=4)

        # 미리보기 텍스트
        row_i += 1
        tk.Label(right, text="미리보기 (현재 ID 중복 확인):", anchor="w").grid(
            row=row_i, column=0, columnspan=2, sticky="w", padx=6)
        row_i += 1
        self._preview_var = tk.StringVar()
        tk.Label(right, textvariable=self._preview_var, anchor="w", fg="#555",
                 wraplength=400, justify="left").grid(
            row=row_i, column=0, columnspan=2, sticky="w", padx=6)
        for v in (self._vars["id"], self._vars["category"]):
            v.trace_add("write", lambda *_: self._update_preview())

    # ── 목록 갱신 ─────────────────────────────────────────────────────────────

    def refresh_list(self) -> None:
        q   = self._search_var.get().strip().lower()
        cat = self._cat_filter_var.get() if hasattr(self, "_cat_filter_var") else "전체"

        self._filtered = [
            item for item in self._app.names
            if (cat == "전체" or item.get("category") == cat)
            and (not q or q in item.get("name", "").lower() or q in str(item.get("id", "")))
        ]
        self._listbox.delete(0, tk.END)
        for item in self._filtered:
            nm = item.get("name", "").replace("\n", " ")
            self._listbox.insert(tk.END, f"[{item.get('id')}] {nm}")
        self._count_var.set(f"총 {len(self._filtered)}건")

    # ── 선택 ─────────────────────────────────────────────────────────────────

    def _on_select(self, _=None) -> None:
        sel = self._listbox.curselection()
        if not sel:
            return
        item = self._filtered[sel[0]]
        self._current_idx = self._app.names.index(item)
        self._vars["id"].set(str(item.get("id", "")))
        self._vars["name"].set(item.get("name", "").replace("\n", " "))
        self._vars["category"].set(item.get("category", "아이템"))
        self._vars["subcategory"].set(item.get("subcategory", ""))

    # ── 미리보기 ─────────────────────────────────────────────────────────────

    def _update_preview(self) -> None:
        try:
            item_id = int(self._vars["id"].get())
        except ValueError:
            self._preview_var.set("")
            return
        cat = self._vars["category"].get()
        duplicates = [
            it for it in self._app.names
            if it.get("id") == item_id and it.get("category") == cat
        ]
        if duplicates:
            names = ", ".join(it.get("name", "?").replace("\n", " ") for it in duplicates)
            self._preview_var.set(f"⚠ 동일 ID+카테고리 기존 항목: {names}")
        else:
            self._preview_var.set("✓ 중복 없음")

    # ── 저장 ─────────────────────────────────────────────────────────────────

    def _save(self) -> None:
        try:
            item_id = int(self._vars["id"].get())
        except ValueError:
            messagebox.showerror("오류", "ID는 정수여야 합니다.")
            return

        name = self._vars["name"].get().strip()
        if not name:
            messagebox.showerror("오류", "이름을 입력하세요.")
            return

        category    = self._vars["category"].get()
        subcategory = self._vars["subcategory"].get().strip()

        new_item = {
            "id":          item_id,
            "name":        name,
            "category":    category,
            "subcategory": subcategory,
        }

        names = self._app.names
        if self._current_idx is not None and self._current_idx < len(names):
            # 기존 항목 수정
            names[self._current_idx] = new_item
        else:
            names.append(new_item)
            self._current_idx = len(names) - 1

        loader.save_names(names)
        self._app.reload_names()
        self.refresh_list()
        messagebox.showinfo("저장 완료", f"[{item_id}] {name} 저장 완료")

    # ── 신규 / 삭제 ──────────────────────────────────────────────────────────

    def _new_item(self) -> None:
        self._current_idx = None
        self._clear_form()

    def _delete_item(self) -> None:
        sel = self._listbox.curselection()
        if not sel:
            return
        item = self._filtered[sel[0]]
        nm = item.get("name", "").replace("\n", " ")
        if not messagebox.askyesno("확인", f"[{item.get('id')}] {nm} 를 삭제하시겠습니까?"):
            return
        self._app.names = [it for it in self._app.names if it is not item]
        loader.save_names(self._app.names)
        self._app.reload_names()
        self._current_idx = None
        self.refresh_list()

    def _clear_form(self) -> None:
        for v in self._vars.values():
            v.set("")
        self._vars["category"].set("아이템")
        self._preview_var.set("")
