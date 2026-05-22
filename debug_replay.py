"""debug/student_*.png 이미지를 재사용해 학생 파싱 로직을 재실행하는 디버그 스크립트.

Usage:
    python debug_replay.py                     # debug/ 폴더 사용
    python debug_replay.py path/to/folder      # 지정 폴더 사용
    python debug_replay.py --no-gpu            # CPU 강제 사용
    python debug_replay.py a/ b/ --compare     # 두 폴더 결과 비교
"""
from __future__ import annotations

import argparse
import pathlib
import sys
from dataclasses import fields

import cv2
import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent))

from scanner import ocr as _ocr_module
from scanner.student import (
    _StudentFrame,
    StudentDetailResult,
    scan_student_detail,
    load_student_names,
)


# ── 가짜 캡처 세션 ────────────────────────────────────────────────────────────

class _ReplaySession:
    """저장된 이미지를 반환하는 가짜 캡처 세션 (WindowsCapture 불필요)."""

    def __init__(self, frame: _StudentFrame) -> None:
        self._frame = frame

    def capture_one(self) -> _StudentFrame:
        return self._frame


# ── 이미지 로드 ───────────────────────────────────────────────────────────────

_FRAME_FIELDS = [f.name for f in fields(_StudentFrame)]


def load_frame(debug_dir: pathlib.Path) -> _StudentFrame:
    """debug/ 폴더의 student_<field>.png 파일들을 로드해 _StudentFrame 반환."""
    missing = []
    images: dict[str, np.ndarray] = {}

    for name in _FRAME_FIELDS:
        path = debug_dir / f"student_{name}.png"
        img = cv2.imread(str(path))
        if img is None:
            missing.append(str(path))
        else:
            images[name] = img

    if missing:
        print(f"[경고] 이미지 없음 ({len(missing)}개):")
        for p in missing:
            print(f"  {p}")
        if len(missing) == len(_FRAME_FIELDS):
            print("[오류] 모든 이미지가 없습니다. 폴더를 확인하세요.")
            sys.exit(1)
        # 누락된 필드는 빈 이미지(1×1 검정)로 대체
        for name in missing:
            field_name = pathlib.Path(name).stem.replace("student_", "")
            images[field_name] = np.zeros((1, 1, 3), dtype=np.uint8)

    return _StudentFrame(**images)


# ── 결과 출력 ─────────────────────────────────────────────────────────────────

def _skill_str(v: int | None) -> str:
    return "MAX" if v is None else str(v)


def _equip_str(level: int | None, tier: int | None) -> str:
    if level is None and tier is None:
        return "미장착"
    lv = f"Lv.{level}" if level is not None else "Lv.?"
    t  = f"T{tier}"   if tier  is not None else "T?"
    return f"{lv}  {t}"


def print_result(result: StudentDetailResult, label: str = "") -> None:
    header = f"─── 파싱 결과 {label} ".ljust(50, "─")
    print(f"\n{header}")
    match_flag = "✓" if result.matched else "✗"
    print(f"  이름       : {result.name}  [{match_flag} {result.match_score:.1f}]")
    print(f"  원본 텍스트: {result.raw_text!r}")
    print(f"  신비 해방  : {result.bond_stars}성")
    print(f"  레벨       : {result.level}")
    print(f"  HP         : {result.hp:,}  해방 Lv.{result.hp_release}{'  MAX' if result.hp_max else ''}")
    print(f"  공격력     : {result.attack:,}  해방 Lv.{result.attack_release}{'  MAX' if result.attack_max else ''}")
    print(f"  치유력     : {result.heal:,}  해방 Lv.{result.heal_release}{'  MAX' if result.heal_max else ''}")
    print(f"  스킬 EX    : {_skill_str(result.skill_ex)}")
    print(f"  스킬 기본  : {_skill_str(result.skill_basic)}")
    print(f"  스킬 강화  : {_skill_str(result.skill_enhanced)}")
    print(f"  스킬 서브  : {_skill_str(result.skill_sub)}")
    print(f"  장비 1     : {_equip_str(result.equip1_level, result.equip1_tier)}")
    print(f"  장비 2     : {_equip_str(result.equip2_level, result.equip2_tier)}")
    print(f"  장비 3     : {_equip_str(result.equip3_level, result.equip3_tier)}")
    print(f"  애용품     : {'T' + str(result.gear_tier) if result.gear_tier else '없음'}")
    ue = "장착" if result.ue_equipped else "미장착"
    ue_detail = f"  Lv.{result.ue_level}  {result.ue_stars}성" if result.ue_equipped else ""
    print(f"  전무       : {ue}{ue_detail}")


def compare_results(a: StudentDetailResult, b: StudentDetailResult,
                    label_a: str, label_b: str) -> None:
    """두 결과를 필드별로 비교해 차이가 있는 항목만 출력."""
    print(f"\n─── 비교: {label_a}  vs  {label_b} {'─' * 20}")

    diffs: list[tuple[str, object, object]] = []
    for f in fields(StudentDetailResult):
        va = getattr(a, f.name)
        vb = getattr(b, f.name)
        if va != vb:
            diffs.append((f.name, va, vb))

    if not diffs:
        print("  차이 없음 ✓")
        return

    col = max(len(name) for name, *_ in diffs)
    for name, va, vb in diffs:
        print(f"  {name:<{col}}  {str(va)!r:>20}  →  {str(vb)!r}")


# ── 진입점 ────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="학생 파싱 리플레이 — debug/student_*.png 이미지로 파싱 재실행"
    )
    parser.add_argument(
        "dirs", nargs="*", default=["debug"],
        metavar="DIR",
        help="student_*.png 이미지가 있는 폴더 (기본: debug). 2개 지정 시 --compare 자동 활성화",
    )
    parser.add_argument(
        "--compare", action="store_true",
        help="폴더 2개의 파싱 결과를 비교",
    )
    parser.add_argument("--no-gpu", dest="gpu", action="store_false", default=None)
    parser.add_argument("--gpu",    dest="gpu", action="store_true")
    args = parser.parse_args()

    dirs = [pathlib.Path(d) for d in args.dirs]
    for d in dirs:
        if not d.exists():
            print(f"[오류] 폴더 없음: {d}")
            sys.exit(1)

    compare = args.compare or len(dirs) >= 2

    if compare and len(dirs) < 2:
        print("[오류] --compare 사용 시 폴더를 2개 지정하세요.")
        sys.exit(1)

    print("OCR 초기화 중...")
    _ocr_module.init(gpu=args.gpu)
    load_student_names()

    results: list[StudentDetailResult] = []
    for d in dirs[:2] if compare else dirs:
        print(f"\n이미지 로드: {d}/student_*.png")
        frame   = load_frame(d)
        session = _ReplaySession(frame)
        print("파싱 중...")
        result = scan_student_detail(session, debug_dir=str(d))
        results.append(result)
        print_result(result, label=str(d))

    if compare and len(results) == 2:
        compare_results(results[0], results[1], str(dirs[0]), str(dirs[1]))


if __name__ == "__main__":
    main()
