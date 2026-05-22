"""temp/ 폴더의 HTML 표를 파싱하여 data/ 폴더에 JSON으로 저장.

대상 파일:
  temp/student_exp.html         → data/student_exp.json
  temp/equipment_level.html     → data/equipment_level.json
  temp/unique_weapon_level.html → data/unique_weapon_level.json

컬럼:
  level, exp, exp_acc, credit, credit_acc

level 값은 레벨업 후 값 사용 ('25 → 26' → 26).
level 1 데이터는 모두 0 (테이블에 없으므로 삽입).
"""
from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path


# ---------------------------------------------------------------------------
# 최소 HTML 파서 (BeautifulSoup 없이 stdlib만 사용)
# ---------------------------------------------------------------------------

class TableParser(HTMLParser):
    """HTML <table> 에서 텍스트 셀을 2D 배열로 추출."""

    def __init__(self) -> None:
        super().__init__()
        self._rows: list[list[str]] = []
        self._current_row: list[str] = []
        self._current_cell: list[str] = []
        self._in_cell = False

    def handle_starttag(self, tag: str, _attrs: list) -> None:
        if tag == "tr":
            self._current_row = []
        elif tag in ("td", "th"):
            self._current_cell = []
            self._in_cell = True
        elif tag == "br" and self._in_cell:
            self._current_cell.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th"):
            self._in_cell = False
            self._current_row.append("".join(self._current_cell).strip())
        elif tag == "tr":
            if self._current_row:
                self._rows.append(self._current_row)

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._current_cell.append(data)

    def rows(self) -> list[list[str]]:
        return self._rows


def parse_table(html: str) -> list[list[str]]:
    p = TableParser()
    p.feed(html)
    return p.rows()


# ---------------------------------------------------------------------------
# 변환 유틸
# ---------------------------------------------------------------------------

def to_int(text: str) -> int:
    """'1,234' → 1234, '2T' → 2, '' → 0"""
    cleaned = text.replace(",", "").strip()
    m = re.match(r"(\d+)", cleaned)
    return int(m.group(1)) if m else 0


def level_from(text: str) -> int:
    """레벨업 후 값 사용: '25 → 26' → 26, '1T → 2T' → 2"""
    parts = text.split("→")
    target = parts[1] if len(parts) >= 2 else parts[0]
    m = re.search(r"(\d+)", target)
    return int(m.group(1)) if m else 0


# ---------------------------------------------------------------------------
# 파싱 로직
# ---------------------------------------------------------------------------

def parse_level_table(rows: list[list[str]]) -> list[dict]:
    """
    컬럼 순서: 레벨 | 경험치 | 누적 경험치 | 크레딧 | 누적 크레딧

    level 1 행(모두 0)을 맨 앞에 삽입.
    """
    # 첫 행이 헤더인지 확인 (숫자로 시작하지 않으면 헤더)
    data_rows = rows[1:] if rows and not rows[0][0][0].isdigit() else rows

    entries: list[dict] = []

    for row in data_rows:
        # 합계 행 등 숫자로 시작하지 않는 행 무시
        if not re.match(r"\d", row[0].strip()):
            continue

        lv = level_from(row[0])
        entries.append({
            "level": lv,
            "exp": to_int(row[1]),
            "exp_acc": to_int(row[2]),
            "credit": to_int(row[3]),
            "credit_acc": to_int(row[4]),
        })

    # level 1 삽입 (all zeros)
    entries.insert(0, {"level": 1, "exp": 0, "exp_acc": 0, "credit": 0, "credit_acc": 0})

    return entries


# ---------------------------------------------------------------------------
# 메인
# ---------------------------------------------------------------------------

JOBS: list[tuple[str, str]] = [
    ("temp/학생_경험치.html",      "data/학생_경험치.json"),
    ("temp/장비_레벨.html",        "data/장비_레벨.json"),
    ("temp/학생_고유무기_강화.html", "data/학생_고유무기_강화.json"),
]


def main() -> None:
    root = Path(__file__).resolve().parent.parent  # 프로젝트 루트

    for src_rel, dst_rel in JOBS:
        src = root / src_rel
        dst = root / dst_rel

        if not src.exists():
            print(f"  [건너뜀] {src_rel} 파일 없음")
            continue

        html = src.read_text(encoding="utf-8")
        rows = parse_table(html)

        if not rows:
            print(f"  [경고] {src_rel} 에서 테이블을 찾지 못했습니다")
            continue

        data = parse_level_table(rows)
        dst.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  저장: {dst_rel}  ({len(data)}행)")


if __name__ == "__main__":
    main()
