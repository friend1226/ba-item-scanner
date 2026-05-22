from __future__ import annotations

import sqlite3
from pathlib import Path

from .config import MIN_CONF_TO_SAVE
from .ocr import OcrResult

_DDL = """
CREATE TABLE IF NOT EXISTS items (
    name       TEXT    NOT NULL,
    category   TEXT    NOT NULL,
    amount     INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    PRIMARY KEY (name, category)
);
"""

_UPSERT = """
INSERT INTO items (name, category, amount, updated_at)
VALUES (?, ?, ?, datetime('now', 'localtime'))
ON CONFLICT(name, category) DO UPDATE SET
    amount     = excluded.amount,
    updated_at = excluded.updated_at;
"""


class Database:
    def __init__(self, db_path: str = "items.db") -> None:
        self.db_path = Path(db_path)
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(_DDL)
            conn.commit()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def upsert(self, result: OcrResult) -> bool:
        """저장 성공 여부 반환. 신뢰도 미달이면 건너뜀."""
        if result.match_method == "ocr" and result.confidence < MIN_CONF_TO_SAVE:
            print(f"  [SKIP] 신뢰도 낮음 ({result.confidence:.2f}): {result.name!r}")
            return False
        with self._connect() as conn:
            conn.execute(_UPSERT, (result.name, result.category, result.amount))
            conn.commit()
        return True

    def upsert_many(self, results: list[OcrResult]) -> int:
        """단일 트랜잭션으로 일괄 upsert. 저장된 건수 반환."""
        saved = 0
        low_conf = []
        rows = []
        for r in results:
            if r.match_method == "ocr" and r.confidence < MIN_CONF_TO_SAVE:
                low_conf.append(r)
            else:
                rows.append((r.name, r.category, r.amount))

        if rows:
            with self._connect() as conn:
                conn.executemany(_UPSERT, rows)
                conn.commit()
            saved = len(rows)

        for r in low_conf:
            print(f"  [SKIP] 신뢰도 낮음 ({r.confidence:.2f}): {r.name!r}")

        return saved

    def fetch_all(self) -> list[dict]:
        """전체 아이템 목록을 카테고리·이름 순으로 반환."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT name, category, amount, updated_at "
                "FROM items ORDER BY category, name"
            ).fetchall()
        return [dict(row) for row in rows]

    def delete(self, name: str, category: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM items WHERE name=? AND category=?", (name, category)
            )
            conn.commit()
