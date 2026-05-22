"""students_materials.json / names.json 로드·저장 유틸."""
from __future__ import annotations

import json
from pathlib import Path

# 프로젝트 루트 기준 경로
_ROOT = Path(__file__).parent.parent.parent
STUDENTS_PATH = _ROOT / "data" / "students_materials.json"
NAMES_PATH    = _ROOT / "data" / "names.json"


# ── names.json ────────────────────────────────────────────────────────────────

def load_names() -> list[dict]:
    return json.loads(NAMES_PATH.read_text(encoding="utf-8"))


def save_names(items: list[dict]) -> None:
    NAMES_PATH.write_text(
        json.dumps(items, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def build_item_id_map(names: list[dict]) -> dict[int, str]:
    """category='아이템' 항목만 포함한 {id: name} 딕셔너리 (오파츠/BD/Note/Gear 전용 아이템 조회용)."""
    return {
        item["id"]: item["name"]
        for item in names
        if item.get("category") == "아이템"
    }


def build_equip_id_map(names: list[dict]) -> dict[int, str]:
    """category='장비' 항목만 포함한 {id: name} 딕셔너리 (Hat/Badge 등 장비 슬롯 조회용)."""
    return {
        item["id"]: item["name"]
        for item in names
        if item.get("category") == "장비"
    }


# ── students_materials.json ───────────────────────────────────────────────────

def load_students() -> list[dict]:
    return json.loads(STUDENTS_PATH.read_text(encoding="utf-8"))


def save_students(students: list[dict]) -> None:
    STUDENTS_PATH.write_text(
        json.dumps(students, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def find_student_index(students: list[dict], path_name: str) -> int:
    """PathName으로 학생 인덱스 반환. 없으면 -1."""
    for i, s in enumerate(students):
        if s.get("PathName") == path_name:
            return i
    return -1
