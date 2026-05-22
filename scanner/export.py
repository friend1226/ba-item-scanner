from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .db import Database

COLUMN_MAP = {
    "name":       "아이템명",
    "category":   "카테고리",
    "amount":     "수량",
    "updated_at": "최종 업데이트",
}

DEFAULT_CSV   = "items.csv"
DEFAULT_EXCEL = "items.xlsx"


def _build_df(records: list[dict]):
    import pandas as pd

    if not records:
        return pd.DataFrame(columns=list(COLUMN_MAP.values()))

    df = pd.DataFrame(records, columns=["category", "name", "amount", "updated_at"])
    df = df.rename(columns=COLUMN_MAP)
    df["수량"] = df["수량"].astype("Int64")
    return df


def to_csv(records: list[dict], path: str = DEFAULT_CSV) -> None:
    df = _build_df(records)
    df.to_csv(path, index=False, encoding="utf-8-sig")
    print(f"CSV 저장 완료: {path}  ({len(df)}건)")


def to_excel(records: list[dict], path: str = DEFAULT_EXCEL) -> None:
    import pandas as pd

    df = _build_df(records)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="인벤토리")
        ws = writer.sheets["인벤토리"]

        # 헤더 고정
        ws.freeze_panes = "A2"

        # 컬럼 너비 자동 조절 (한글 1.8배 가중치)
        for col_cells in ws.columns:
            max_len = 0
            for cell in col_cells:
                if cell.value is None:
                    continue
                s = str(cell.value)
                # 한글은 2바이트로 계산
                length = sum(1.8 if ord(c) > 127 else 1.0 for c in s)
                max_len = max(max_len, length)
            col_letter = col_cells[0].column_letter
            ws.column_dimensions[col_letter].width = max_len + 2

    print(f"Excel 저장 완료: {path}  ({len(df)}건)")


def export(database: "Database",
           fmt: str = "both",
           csv_path: str = DEFAULT_CSV,
           excel_path: str = DEFAULT_EXCEL) -> None:
    records = database.fetch_all()
    if not records:
        print("저장된 아이템이 없습니다.")
        return

    if fmt in ("csv", "both"):
        to_csv(records, csv_path)
    if fmt in ("excel", "both"):
        to_excel(records, excel_path)
