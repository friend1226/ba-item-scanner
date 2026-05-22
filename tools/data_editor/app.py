"""메인 애플리케이션 창 (Notebook 탭 구성)."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from . import loader
from .item_tab import ItemTab
from .student_tab import StudentTab


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("BA 데이터 에디터")
        self.geometry("1100x780")
        self.resizable(True, True)

        # ── 데이터 로드 ──
        self.names: list[dict] = loader.load_names()
        self.students: list[dict] = loader.load_students()
        self.id_map: dict[int, str] = loader.build_item_id_map(self.names)

        # ── Notebook ──
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=6, pady=6)

        self.student_tab = StudentTab(nb, self)
        self.item_tab    = ItemTab(nb, self)

        nb.add(self.student_tab, text="학생 편집")
        nb.add(self.item_tab,    text="아이템 편집")

    def reload_names(self) -> None:
        """names.json 재로드 (아이템 탭에서 저장 후 호출)."""
        self.names  = loader.load_names()
        self.id_map = loader.build_item_id_map(self.names)
        self.student_tab.refresh_gear_items()

    def reload_students(self) -> None:
        """students_materials.json 재로드."""
        self.students = loader.load_students()
        self.student_tab.refresh_list()
