from __future__ import annotations

import argparse
import threading
import unicodedata
from pathlib import Path

import cv2
from pynput import keyboard

import scanner.export as export_module
import scanner.matcher as matcher
import scanner.ocr as ocr
from scanner.capture import CaptureSession, MouseAutomation, FrameBuffer
from scanner.db import Database
from scanner.ocr import batch_recognize
from scanner.student import StudentCaptureSession, scan_student_detail, load_student_names


# ──────────────────────────── CLI ────────────────────────────

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="블루 아카이브 인벤토리 스캐너",
    )
    parser.add_argument(
        "--show", action="store_true",
        help="DB에 저장된 아이템 목록 출력 후 종료",
    )
    parser.add_argument(
        "--export", choices=["csv", "excel", "both"], default=None,
        metavar="FORMAT",
        help="저장된 아이템 내보내기 (csv / excel / both)",
    )
    parser.add_argument("--out-csv",   default="items.csv",  help="CSV 경로")
    parser.add_argument("--out-excel", default="items.xlsx", help="Excel 경로")
    parser.add_argument("--db",        default="items.db",   help="DB 파일 경로")
    parser.add_argument("--pages",     type=int, default=3,
                        help="스캔할 페이지 수 (기본값: 3)")
    parser.add_argument("--no-gpu",    action="store_true",
                        help="GPU 자동 감지를 비활성화하고 CPU 강제 사용")
    parser.add_argument("--debug",     action="store_true",
                        help="캡처 이미지를 debug/ 폴더에 저장 (좌표 검증용)")
    parser.add_argument("--once",      action="store_true",
                        help="현재 화면 1장만 캡처·인식 후 종료 (좌표 테스트용)")
    return parser.parse_args()


# ──────────────────────────── 조회 ────────────────────────────

def _dw(s: str) -> int:
    """문자열의 터미널 표시 너비 (한글 등 전각 = 2, 나머지 = 1)."""
    return sum(2 if unicodedata.east_asian_width(c) in ("W", "F") else 1 for c in s)

def _ljust(s: str, width: int) -> str:
    return s + " " * max(0, width - _dw(s))

def _rjust(s: str, width: int) -> str:
    return " " * max(0, width - _dw(s)) + s


def show_table(db: Database) -> None:
    records = db.fetch_all()
    if not records:
        print("저장된 아이템이 없습니다.")
        return

    COL = (8, 40, 8)  # 카테고리, 아이템명, 수량 표시 너비
    header = f"\n{_ljust('카테고리', COL[0])}  {_ljust('아이템명', COL[1])}  {_rjust('수량', COL[2])}  최종 업데이트"
    print(header)
    print("-" * (COL[0] + 2 + COL[1] + 2 + COL[2] + 2 + 19))
    for r in records:
        amt = f"{r['amount']:,}"
        print(f"{_ljust(r['category'], COL[0])}  {_ljust(r['name'], COL[1])}  {_rjust(amt, COL[2])}  {r['updated_at']}")
    print(f"\n총 {len(records)}건")


# ──────────────────────────── 디버그 ────────────────────────────

def save_debug_frames(frames: list[FrameBuffer], debug_dir: str = "debug") -> None:
    out = Path(debug_dir)
    out.mkdir(exist_ok=True)
    for i, buf in enumerate(frames):
        p = str(out / f"frame_{i:03d}")
        cv2.imwrite(f"{p}_category.png",    buf.category)
        cv2.imwrite(f"{p}_item_name.png",   buf.item_name)
        cv2.imwrite(f"{p}_item_amount.png", buf.item_amount)
        cv2.imwrite(f"{p}_equip_name.png",  buf.equip_name)
        cv2.imwrite(f"{p}_equip_amount.png",buf.equip_amount)
        if buf.icon_item is not None:
            cv2.imwrite(f"{p}_icon_item.png", buf.icon_item)
        if buf.icon_equip is not None:
            cv2.imwrite(f"{p}_icon_equip.png", buf.icon_equip)
    print(f"  [DEBUG] {len(frames)}프레임 → {debug_dir}/")


# ──────────────────────────── 스캔 ────────────────────────────

def run_student_scan(student_session: StudentCaptureSession) -> None:
    """현재 학생 기본 정보 화면에서 전체 정보 스캔."""
    from pathlib import Path
    Path("debug").mkdir(exist_ok=True)
    r = scan_student_detail(student_session, debug_dir="debug")

    match_tag = f"✓ ({r.match_score:.1f})" if r.matched else f"? (매칭 실패, 점수={r.match_score:.1f})"

    def _skill(v: int | None) -> str:
        return "MAX" if v is None else f"Lv.{v}"

    def _equip(level: int | None, tier: int | None) -> str:
        if tier is None:
            return "미장착"
        lv_str = f"Lv.{level} " if level is not None else ""
        return f"{lv_str}T{tier}"

    def _stat(val: int, rel: int, mx: bool) -> str:
        mx_str = " (MAX)" if mx else ""
        return f"{val:,}  해방 Lv.{rel}{mx_str}"

    print(f"\n[학생 스캔]")
    print(f"  이름:      {r.name}  {match_tag}")
    print(f"  신비 해방: {'★' * r.bond_stars} ({r.bond_stars}성)")
    print(f"  레벨:      Lv.{r.level}")
    print(f"  체력:      {_stat(r.hp, r.hp_release, r.hp_max)}")
    print(f"  공격력:    {_stat(r.attack, r.attack_release, r.attack_max)}")
    print(f"  치유력:    {_stat(r.heal, r.heal_release, r.heal_max)}")
    print(f"  스킬:      EX {_skill(r.skill_ex)} | 기본 {_skill(r.skill_basic)} | 강화 {_skill(r.skill_enhanced)} | 서브 {_skill(r.skill_sub)}")
    print(f"  장비1:     {_equip(r.equip1_level, r.equip1_tier)}")
    print(f"  장비2:     {_equip(r.equip2_level, r.equip2_tier)}")
    print(f"  장비3:     {_equip(r.equip3_level, r.equip3_tier)}")
    print(f"  애용품:    {'미장착' if r.gear_tier is None else f'T{r.gear_tier}'}")
    ue_str = f"Lv.{r.ue_level} {'★' * r.ue_stars} ({r.ue_stars}성)" if r.ue_equipped else "미장착"
    print(f"  전무:      {ue_str}")
    print(f"  원문:      {r.raw_text!r}\n")


def run_one(session: CaptureSession) -> None:
    """현재 화면 1장 캡처 → OCR 결과 출력 (DB 저장 없음)."""
    print("\n[단일 캡처]")
    session.capture_one()
    frames = session.pop_frames()
    if not frames:
        print("  캡처 실패")
        return

    buf = frames[0]
    save_debug_frames([buf], debug_dir="debug")
    result = ocr.recognize(buf, debug_prefix="debug/frame_one")
    if result is None:
        print("  인식 결과 없음 (빈 슬롯 또는 카테고리 미인식)")
    else:
        name = result.name.replace("\n", " ")
        print(f"  [{result.category}] {name}: {result.amount:,}  신뢰도={result.confidence:.3f}  방법={result.match_method}  raw={result.raw_name!r}")
    print()


def run_scan(
    session: CaptureSession,
    mouse_ctrl: MouseAutomation,
    db: Database,
    pages: int,
    debug: bool = False,
) -> None:
    print("\n[스캔 시작]")
    all_frames = []

    for page in range(pages):
        print(f"  페이지 {page + 1}/{pages} 스캔 중...")
        mouse_ctrl.click_grid(session)
        frames = session.pop_frames()
        all_frames.extend(frames)
        print(f"    → {len(frames)}개 슬롯 캡처")

        if page < pages - 1:
            print("  스크롤 중...")
            mouse_ctrl.scroll_down()

    if debug:
        save_debug_frames(all_frames)

    print(f"\n  OCR 처리 중... (총 {len(all_frames)}프레임)")
    results = batch_recognize(all_frames, debug_dir="debug" if debug else None)

    # (category, name) 기준 중복 제거 — 신뢰도가 가장 높은 것 유지, 중복 횟수 기록
    seen: dict[tuple[str, str], tuple] = {}   # key → (OcrResult, count)
    for r in results:
        key = (r.category, r.name)
        if key not in seen or r.confidence > seen[key][0].confidence:
            seen[key] = (r, seen[key][1] + 1 if key in seen else 1)
        else:
            seen[key] = (seen[key][0], seen[key][1] + 1)
    deduped = [r for r, _ in seen.values()]
    dup_count = {key: cnt for key, (_, cnt) in seen.items()}

    saved = db.upsert_many(deduped)

    print(f"\n  인식 결과:")
    for r in deduped:
        name = r.name.replace("\n", " ")
        dup = f"  (×{dup_count[(r.category, r.name)]})" if dup_count[(r.category, r.name)] > 1 else ""
        print(f"    [{r.category}] {name}: {r.amount:,}  신뢰도={r.confidence:.3f}  방법={r.match_method}{dup}")

    print(f"\n[완료] {saved}건 저장됨 → {db.db_path}\n")


# ──────────────────────────── 핫키 ────────────────────────────

def start_listener(
    session: CaptureSession,
    student_session: StudentCaptureSession,
    mouse_ctrl: MouseAutomation,
    db: Database,
    pages: int,
    debug: bool = False,
) -> None:
    lock = threading.Lock()

    def on_press(key):
        try:
            ch = key.char
        except AttributeError:
            return

        if ch == "/":
            if not lock.acquire(blocking=False):
                print("  이미 스캔 중입니다.")
                return
            try:
                run_one(session)
            except Exception as e:
                print(f"[오류] {e}")
            finally:
                lock.release()
        elif ch == "\\":
            if not lock.acquire(blocking=False):
                print("  이미 스캔 중입니다.")
                return
            try:
                run_scan(session, mouse_ctrl, db, pages, debug=debug)
            except Exception as e:
                print(f"[오류] {e}")
            finally:
                lock.release()
        elif ch == "p":
            if not lock.acquire(blocking=False):
                print("  이미 스캔 중입니다.")
                return
            try:
                run_student_scan(student_session)
            except Exception as e:
                print(f"[오류] {e}")
            finally:
                lock.release()

    def on_release(key):
        if key == keyboard.Key.backspace:
            return False  # 리스너 종료

    print("[ BA Item Scanner ]")
    print(f"  \\ 키  : 인벤토리 스캔 ({pages}페이지)")
    print("  / 키  : 현재 화면 1장 테스트 캡처 (DB 저장 없음)")
    print("  p 키  : 학생 정보 스캔 (이름 + 신비 해방)")
    print("  Backspace : 종료\n")

    with keyboard.Listener(on_press=on_press, on_release=on_release) as listener:
        listener.join()


# ──────────────────────────── 진입점 ────────────────────────────

def main() -> None:
    args = parse_args()
    db = Database(args.db)

    if args.show:
        show_table(db)
        return

    if args.export:
        export_module.export(
            db,
            fmt=args.export,
            csv_path=args.out_csv,
            excel_path=args.out_excel,
        )
        return

    # OCR + matcher 초기화 (공통)
    use_gpu = not args.no_gpu
    t_matcher  = threading.Thread(target=matcher.load, daemon=True)
    t_ocr      = threading.Thread(target=ocr.init, args=(None if use_gpu else False,), daemon=True)
    t_students = threading.Thread(target=load_student_names, daemon=True)
    t_matcher.start()
    t_ocr.start()
    t_students.start()
    t_matcher.join()
    t_ocr.join()
    t_students.join()

    session         = CaptureSession()
    student_session = StudentCaptureSession()
    mouse_ctrl      = MouseAutomation()

    if args.once:
        run_one(session)
        return

    start_listener(session, student_session, mouse_ctrl, db, pages=args.pages, debug=args.debug)


if __name__ == "__main__":
    main()
