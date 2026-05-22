"""학생 기본 정보 화면에서 이름, 신비 해방(별), 레벨, 스탯, 스킬, 장비 정보를 추출."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import cv2
import numpy as np
from windows_capture import Frame, InternalCaptureControl, WindowsCapture

from .config import STUDENT_REGIONS, TASKBAR_H, WINDOW_NAME, STUDENTS_DATA_PATH, STUDENT_NAME_FUZZY_THRESHOLD

# 한글 음절 전체(가-힣) + 괄호: readtext allowlist로 사용해 라틴 문자 오인식 방지
_HANGUL_ALLOWLIST = "".join(chr(c) for c in range(0xAC00, 0xD7A4)) + "()"

# 숫자 전용 allowlist 변형
_STAT_ALLOWLIST  = "0123456789Lv.MAX(),"
_SKILL_ALLOWLIST = "0123456789Lv.MAX"

# Regex
_LV_RE       = re.compile(r"(?:[Ll][Vv][.\s]*(\d+)|(\d+)\s*[Ll][Vv])")
_STAT_NUM_RE = re.compile(r"[\d,]{3,}")   # 스탯값은 세 자리 이상
_MAX_RE      = re.compile(r"[Mm][Aa][Xx]")


# ── 학생 이름 목록 로드 ───────────────────────────────────────────────────────

_student_names: list[str] = []


def load_student_names() -> None:
    global _student_names
    import json
    data = json.loads(STUDENTS_DATA_PATH.read_bytes().decode("utf-8"))
    _student_names = [entry["Name"] for entry in data]
    print(f"  [student] 학생 이름 목록: {len(_student_names)}명")


def fuzzy_match_student(raw_name: str) -> tuple[str, float, bool] | None:
    """OCR 이름을 students_materials.json의 Name과 퍼지 매칭.

    Returns (최고_매칭_이름, 점수, 임계값_통과_여부), 또는 None (후보 없음).
    """
    if not _student_names or not raw_name.strip():
        return None
    from rapidfuzz import process, fuzz

    name_len = len(raw_name.strip())

    raw_stripped = raw_name.strip()

    # 짧은 이름은 부분 문자열로 긴 이름에 매칭되는 오류 방지 → 길이 필터링
    if name_len <= 2:
        candidates = [n for n in _student_names if len(n) == name_len] or _student_names
        threshold = 45
        best = max(candidates, key=lambda c: (
            sum(a == b for a, b in zip(raw_stripped, c)),
            fuzz.WRatio(raw_stripped, c),
        ))
        score = fuzz.WRatio(raw_stripped, best)
        return (best, float(score), score >= threshold)
    elif name_len <= 4:
        candidates = [n for n in _student_names if abs(len(n) - name_len) <= 1] or _student_names
        threshold = 60
    else:
        candidates = [n for n in _student_names if abs(len(n) - name_len) <= 3] or _student_names
        threshold = STUDENT_NAME_FUZZY_THRESHOLD

    result = process.extractOne(raw_name, candidates, scorer=fuzz.WRatio)
    if result is None:
        return None
    matched, score, _ = result
    return (matched, float(score), score >= threshold)


# ── 결과 ──────────────────────────────────────────────────────────────────────

@dataclass
class StudentDetailResult:
    # ── 이름 / 신비 해방 ──────────────────────────────────────────────────────
    name: str
    bond_stars: int
    matched:     bool  = field(default=False, repr=False)
    match_score: float = field(default=0.0,   repr=False)
    raw_text:    str   = field(default="",    repr=False)

    # ── 레벨 ─────────────────────────────────────────────────────────────────
    level: int = 0

    # ── 스탯 (스탯값, 능력해방 레벨, MAX 여부) ────────────────────────────────
    hp:             int  = 0
    hp_release:     int  = 0
    hp_max:         bool = False
    attack:         int  = 0
    attack_release: int  = 0
    attack_max:     bool = False
    heal:           int  = 0
    heal_release:   int  = 0
    heal_max:       bool = False

    # ── 스킬 레벨 (None = MAX) ────────────────────────────────────────────────
    skill_ex:       int | None = 0
    skill_basic:    int | None = 0
    skill_enhanced: int | None = 0
    skill_sub:      int | None = 0

    # ── 장비 (None = 미장착) ──────────────────────────────────────────────────
    equip1_level: int | None = None
    equip1_tier:  int | None = None
    equip2_level: int | None = None
    equip2_tier:  int | None = None
    equip3_level: int | None = None
    equip3_tier:  int | None = None
    gear_tier:    int | None = None   # 애용품은 레벨 없음

    # ── 고유무기(전무) ─────────────────────────────────────────────────────────
    ue_equipped: bool = False
    ue_level:    int  = 0
    ue_stars:    int  = 0   # 0~4


# ── 파싱 헬퍼 ─────────────────────────────────────────────────────────────────

def _parse_lv(text: str) -> int:
    """"Lv.N" 또는 "N Lv." 패턴에서 N 반환. 없으면 0."""
    m = _LV_RE.search(text)
    return int(m.group(1) or m.group(2)) if m else 0


def _parse_stat(text: str) -> tuple[int, int, bool]:
    """{스탯값} Lv.{해방레벨} (MAX)? → (stat, release_lv, is_max)."""
    nums = _STAT_NUM_RE.findall(text)
    stat = int(nums[0].replace(",", "")) if nums else 0
    release_lv = _parse_lv(text)
    is_max = bool(_MAX_RE.search(text))
    return stat, release_lv, is_max


def _parse_skill_lv(text: str) -> int | None:
    """"Lv.N" / "N Lv." → N,  "MAX" → None (미인식 → 0)."""
    if _MAX_RE.search(text):
        return None
    m = _LV_RE.search(text)
    return int(m.group(1) or m.group(2)) if m else 0



# ── 별 카운트 (픽셀 기반) ──────────────────────────────────────────────────────

# 신비 해방 별 — 황금색 HSV
_STAR_HSV_LOW  = np.array([18, 150, 150], dtype=np.uint8)
_STAR_HSV_HIGH = np.array([38, 255, 255], dtype=np.uint8)

# 실측값 기반 선형 파라미터 (2~5성 측정치로 도출)
_STAR_OFFSET   = 0.011
_STAR_PER_STAR = 0.049


def count_stars_by_color(img_bgr: np.ndarray, debug: bool = False) -> int:
    """별 영역 이미지에서 황금색 픽셀 비율로 별 개수(1~5)를 추정."""
    hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, _STAR_HSV_LOW, _STAR_HSV_HIGH)
    total = img_bgr.shape[0] * img_bgr.shape[1]
    gold_ratio = np.count_nonzero(mask) / total

    stars = round((gold_ratio - _STAR_OFFSET) / _STAR_PER_STAR)
    result = max(1, min(5, stars))

    if debug:
        print(f"  [stars] gold_ratio={gold_ratio:.4f}  → {result}성")

    return result


# ── 전무 색상 판별 ─────────────────────────────────────────────────────────────

# 스킬 MAX 판별 — 오렌지/황금색 텍스트 HSV
# 실측: MAX=0.39~0.41, Lv.n=0.10~0.11 → 중간값 0.20 을 임계값으로 사용
_MAX_AMBER_LOW       = np.array([15,  0, 80], dtype=np.uint8)
_MAX_AMBER_HIGH      = np.array([35, 255, 255], dtype=np.uint8)
_MAX_AMBER_THRESHOLD = 0.20   # MAX와 Lv.n 사이 중간값

# 전무 장착 여부 — 노란색 아이콘 HSV
_UE_YELLOW_LOW  = np.array([15, 120, 150], dtype=np.uint8)
_UE_YELLOW_HIGH = np.array([40, 255, 255], dtype=np.uint8)
_UE_EQUIPPED_THRESHOLD = 0.05   # 노란 픽셀 비율 5% 이상 → 장착

# 전무 성급 — 하늘색(azure/sky-blue) 별 HSV
# 실측(debug/student_ue_stars.png, 4성): H 분포 = 90~110, 주봉 H=100~105
# S 하한을 낮게 설정해 별 주변 글로우(발광) 픽셀도 포함
_UE_CYAN_LOW  = np.array([ 88,  40, 150], dtype=np.uint8)
_UE_CYAN_HIGH = np.array([115, 255, 255], dtype=np.uint8)

# 선형 파라미터 — 실측값 기반
# 4성 ratio=0.3118 → per_star=0.078, 0성 ratio≈0 → offset=0
_UE_STAR_OFFSET   = 0.000
_UE_STAR_PER_STAR = 0.078


def is_ue_equipped_by_color(img_bgr: np.ndarray, debug: bool = False) -> bool:
    """전무 아이콘 영역에서 노란 픽셀 비율로 장착 여부 판별."""
    hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, _UE_YELLOW_LOW, _UE_YELLOW_HIGH)
    ratio = np.count_nonzero(mask) / (img_bgr.shape[0] * img_bgr.shape[1])
    equipped = ratio >= _UE_EQUIPPED_THRESHOLD
    if debug:
        print(f"  [ue_equipped] yellow_ratio={ratio:.4f}  → {'장착' if equipped else '미장착'}")
    return equipped


def count_ue_stars_by_color(img_bgr: np.ndarray, debug: bool = False) -> int:
    """전무 성급 영역에서 하늘색 픽셀 비율로 성급(0~4)을 추정.

    별 4개가 인접해 connected components 로 분리되지 않으므로 선형 모델 사용.
    실측값: 4성 ratio=0.3118 → per_star=0.078, 0성 ratio≈0.
    """
    hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, _UE_CYAN_LOW, _UE_CYAN_HIGH)
    total = img_bgr.shape[0] * img_bgr.shape[1]
    ratio = np.count_nonzero(mask) / total

    stars = round((ratio - _UE_STAR_OFFSET) / _UE_STAR_PER_STAR)
    result = max(0, min(4, stars))

    if debug:
        print(f"  [ue_stars] ratio={ratio:.4f}  → {result}성")

    return result


# ── 이름 파싱 ─────────────────────────────────────────────────────────────────

def parse_name(text: str) -> str:
    """OCR 텍스트에서 학생 이름만 추출.

    예상 입력:
        "아야네(수영복) ★★★★★"
        "와카모 ★★★★★"
    """
    star_idx = text.find("★")
    if star_idx > 0:
        return text[:star_idx].strip()
    return text.strip()


# ── 캡처 ──────────────────────────────────────────────────────────────────────

@dataclass
class _StudentFrame:
    name_bond:      np.ndarray
    bond_stars:     np.ndarray
    level:          np.ndarray
    hp:             np.ndarray
    attack:         np.ndarray
    heal:           np.ndarray
    skill_ex:       np.ndarray
    skill_basic:    np.ndarray
    skill_enhanced: np.ndarray
    skill_sub:      np.ndarray
    equip1_level:   np.ndarray
    equip1_tier:    np.ndarray
    equip2_level:   np.ndarray
    equip2_tier:    np.ndarray
    equip3_level:   np.ndarray
    equip3_tier:    np.ndarray
    gear_tier:      np.ndarray
    ue_equipped:    np.ndarray
    ue_level:       np.ndarray
    ue_stars:       np.ndarray


class StudentCaptureSession:
    """학생 기본 정보 화면의 전체 영역을 캡처."""

    def __init__(self, window_name: str = WINDOW_NAME) -> None:
        self._pending = False
        self._queue: list[_StudentFrame] = []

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

            r = STUDENT_REGIONS
            self._queue.append(_StudentFrame(
                name_bond      = crop(*r["name_bond"]),
                bond_stars     = crop(*r["bond_stars"]),
                level          = crop(*r["level"]),
                hp             = crop(*r["hp"]),
                attack         = crop(*r["attack"]),
                heal           = crop(*r["heal"]),
                skill_ex       = crop(*r["skill_ex"]),
                skill_basic    = crop(*r["skill_basic"]),
                skill_enhanced = crop(*r["skill_enhanced"]),
                skill_sub      = crop(*r["skill_sub"]),
                equip1_level   = crop(*r["equip1_level"]),
                equip1_tier    = crop(*r["equip1_tier"]),
                equip2_level   = crop(*r["equip2_level"]),
                equip2_tier    = crop(*r["equip2_tier"]),
                equip3_level   = crop(*r["equip3_level"]),
                equip3_tier    = crop(*r["equip3_tier"]),
                gear_tier      = crop(*r["gear_tier"]),
                ue_equipped    = crop(*r["ue_equipped"]),
                ue_level       = crop(*r["ue_level"]),
                ue_stars       = crop(*r["ue_stars"]),
            ))
            ctrl.stop()

        @self._wc.event
        def on_closed() -> None:
            pass

    def capture_one(self) -> _StudentFrame:
        self._pending = True
        self._wc.start_free_threaded().wait()
        return self._queue.pop()


# ── OCR 헬퍼 ─────────────────────────────────────────────────────────────────

def _upscale(img: np.ndarray, target_h: int) -> np.ndarray:
    h = img.shape[0]
    if h >= target_h:
        return img
    scale = target_h / h
    return cv2.resize(img, (0, 0), fx=scale, fy=scale, interpolation=cv2.INTER_LANCZOS4)


def _prep_numeric(img: np.ndarray, target_h: int, pad: int = 10) -> np.ndarray:
    """업스케일(LANCZOS4) → 그레이스케일 → 패딩.

    게임 UI 텍스트는 외곽선 + 고대비라 이진화/CLAHE 가 오히려 노이즈를 증폭.
    EasyOCR 의 내부 처리에 맡긴다.
    """
    h = img.shape[0]
    if h < target_h:
        scale = target_h / h
        img = cv2.resize(img, (0, 0), fx=scale, fy=scale, interpolation=cv2.INTER_LANCZOS4)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    return cv2.copyMakeBorder(gray, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=0)


def _ocr_text(reader, img: np.ndarray, target_h: int, allowlist: str | None = None) -> str:
    """이미지를 전처리 후 OCR → 이어붙인 텍스트 반환."""
    proc = _prep_numeric(img, target_h)
    kw = {"detail": 0}
    if allowlist:
        kw["allowlist"] = allowlist
    results = reader.readtext(proc, **kw)
    return " ".join(results).strip()


def _prep_ocr(img: np.ndarray, target_h: int, pad: int = 12) -> np.ndarray:
    return _prep_numeric(img, target_h, pad=pad)




# ── 스캔 ──────────────────────────────────────────────────────────────────────

def scan_student_detail(
    session: StudentCaptureSession,
    debug_dir: str | None = None,
) -> StudentDetailResult:
    """현재 학생 기본 정보 화면에서 전체 정보를 스캔.

    debug_dir: 지정 시 캡처 이미지를 해당 폴더에 저장.
    """
    from . import ocr as _ocr  # 순환 import 방지

    frame = session.capture_one()
    reader = _ocr._reader_instance()
    dbg = debug_dir is not None

    if dbg:
        import pathlib
        pathlib.Path(debug_dir).mkdir(exist_ok=True)

        def _save(name: str, img: np.ndarray) -> None:
            cv2.imwrite(f"{debug_dir}/student_{name}.png", img)

        _save("name_bond",      frame.name_bond)
        _save("bond_stars",     frame.bond_stars)
        _save("level",          frame.level)
        _save("hp",             frame.hp)
        _save("attack",         frame.attack)
        _save("heal",           frame.heal)
        _save("skill_ex",       frame.skill_ex)
        _save("skill_basic",    frame.skill_basic)
        _save("skill_enhanced", frame.skill_enhanced)
        _save("skill_sub",      frame.skill_sub)
        _save("equip1_level",   frame.equip1_level)
        _save("equip1_tier",    frame.equip1_tier)
        _save("equip2_level",   frame.equip2_level)
        _save("equip2_tier",    frame.equip2_tier)
        _save("equip3_level",   frame.equip3_level)
        _save("equip3_tier",    frame.equip3_tier)
        _save("gear_tier",      frame.gear_tier)
        _save("ue_equipped",    frame.ue_equipped)
        _save("ue_level",       frame.ue_level)
        _save("ue_stars",       frame.ue_stars)

    # ── 이름 ──
    img_up = _upscale(frame.name_bond, 150)
    name_results = reader.readtext(img_up, detail=1, allowlist=_HANGUL_ALLOWLIST)
    name_results.sort(key=lambda r: r[0][0][1])
    raw_text = " ".join(r[1] for r in name_results).strip()
    raw_name = parse_name(raw_text)
    match_result = fuzzy_match_student(raw_name)
    if match_result is not None:
        matched_name, match_score, passed = match_result
    else:
        matched_name, match_score, passed = None, 0.0, False
    name = matched_name if passed else raw_name

    # ── 신비 해방 별 ──
    ocr_stars = raw_text.count("★")
    if 1 <= ocr_stars <= 5:
        bond = ocr_stars
    else:
        bond = count_stars_by_color(frame.bond_stars, debug=dbg)

    # ── 레벨 ──
    # config에서 이미 "Lv." 접두사 제외 → 우측 크롭 없이 digit-only OCR
    level_text = _ocr_text(reader, frame.level, 60, "0123456789")
    try:
        level = int(level_text.replace(" ", ""))
    except ValueError:
        level = 0
    if dbg:
        print(f"  [level] raw={level_text!r}  → {level}")

    # ── 스탯 ──
    def _scan_stat(img: np.ndarray, label: str) -> tuple[int, int, bool]:
        text = _ocr_text(reader, img, 60, _STAT_ALLOWLIST)
        val, rel, mx = _parse_stat(text)
        if dbg:
            print(f"  [{label}] raw={text!r}  → stat={val} release_lv={rel} max={mx}")
        return val, rel, mx

    hp,     hp_release,     hp_max     = _scan_stat(frame.hp,     "hp")
    attack, attack_release, attack_max = _scan_stat(frame.attack, "attack")
    heal,   heal_release,   heal_max   = _scan_stat(frame.heal,   "heal")

    # ── 스킬 레벨 ──
    def _scan_skill(img: np.ndarray, label: str) -> int | None:
        # MAX 판별: OCR 전에 색상으로 먼저 확인 (M → 4/A 오인식 방지)
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        amber_mask = cv2.inRange(hsv, _MAX_AMBER_LOW, _MAX_AMBER_HIGH)
        amber_ratio = np.count_nonzero(amber_mask) / (img.shape[0] * img.shape[1])
        if amber_ratio >= _MAX_AMBER_THRESHOLD:
            if dbg:
                print(f"  [{label}] MAX (amber_ratio={amber_ratio:.3f})")
            return None
        text = _ocr_text(reader, img, 60, _SKILL_ALLOWLIST)
        val = _parse_skill_lv(text)
        if dbg:
            print(f"  [{label}] raw={text!r}  amber={amber_ratio:.3f}  → {val!r}")
        return val

    skill_ex       = _scan_skill(frame.skill_ex,       "skill_ex")
    skill_basic    = _scan_skill(frame.skill_basic,    "skill_basic")
    skill_enhanced = _scan_skill(frame.skill_enhanced, "skill_enhanced")
    skill_sub      = _scan_skill(frame.skill_sub,      "skill_sub")

    # ── 장비 ──
    def _scan_equip_level(img: np.ndarray, label: str) -> int | None:
        """레벨 영역에서 숫자 추출. 미장착이면 None.
        config 단계에서 'Lv.' 가 이미 제외돼 있어 추가 크롭 없이 전체 사용."""
        proc = _prep_numeric(img, 160)

        if dbg and debug_dir:
            import pathlib
            cv2.imwrite(str(pathlib.Path(debug_dir) / f"student_{label}_level_ocr_input.png"), proc)
        results = reader.readtext(proc, detail=1, allowlist="0123456789")
        text = "".join(t for _, t, _ in results)
        if dbg:
            print(f"  [{label}_level] raw={text!r} detections={[(t, f'{c:.2f}') for _, t, c in results]}")

        digits = re.sub(r"[^0-9]", "", text)
        try:
            val = int(digits)
            val = val if 1 <= val <= 90 else 0
        except ValueError:
            val = 0
        if dbg:
            print(f"  [{label}_level] → {val if val else None}")
        return val if val else None

    def _scan_equip_tier(img: np.ndarray, label: str) -> int | None:
        """티어 sub-crop에서 OCR. crop에 'T'+숫자 포함. 미장착이면 None."""
        proc = _prep_ocr(img, 160)
        results = reader.readtext(proc, detail=0, allowlist="T0123456789")
        text = "".join(results).strip()
        digits = re.sub(r"[^0-9]", "", text)
        try:
            val = int(digits)
            # T가 7로 오인식되면 앞자리 포함 > 10이 됨 (티어 범위: 1~10)
            if val > 10 and len(digits) > 1:
                val = int(digits[1:])
        except ValueError:
            val = None
        if dbg:
            print(f"  [{label}_tier] raw={text!r}  → {val}")
        return val

    equip1_level = _scan_equip_level(frame.equip1_level, "equip1")
    equip1_tier  = _scan_equip_tier(frame.equip1_tier,   "equip1")
    equip2_level = _scan_equip_level(frame.equip2_level, "equip2")
    equip2_tier  = _scan_equip_tier(frame.equip2_tier,   "equip2")
    equip3_level = _scan_equip_level(frame.equip3_level, "equip3")
    equip3_tier  = _scan_equip_tier(frame.equip3_tier,   "equip3")

    gear_tier = _scan_equip_tier(frame.gear_tier, "gear")

    # ── 전무 ──
    ue_equipped = is_ue_equipped_by_color(frame.ue_equipped, debug=dbg)
    ue_stars    = count_ue_stars_by_color(frame.ue_stars,    debug=dbg)

    ue_level_text = _ocr_text(reader, frame.ue_level, 60, "0123456789")
    try:
        ue_level = int(ue_level_text.replace(" ", ""))
    except ValueError:
        ue_level = 0
    if dbg:
        print(f"  [ue_level] raw={ue_level_text!r}  → {ue_level}")

    return StudentDetailResult(
        name=name, bond_stars=bond,
        matched=passed, match_score=match_score, raw_text=raw_text,
        level=level,
        hp=hp, hp_release=hp_release, hp_max=hp_max,
        attack=attack, attack_release=attack_release, attack_max=attack_max,
        heal=heal, heal_release=heal_release, heal_max=heal_max,
        skill_ex=skill_ex, skill_basic=skill_basic,
        skill_enhanced=skill_enhanced, skill_sub=skill_sub,
        equip1_level=equip1_level, equip1_tier=equip1_tier,
        equip2_level=equip2_level, equip2_tier=equip2_tier,
        equip3_level=equip3_level, equip3_tier=equip3_tier,
        gear_tier=gear_tier,
        ue_equipped=ue_equipped, ue_level=ue_level, ue_stars=ue_stars,
    )


# 하위 호환 별칭
def scan_name_and_bond(session: StudentCaptureSession, debug_dir: str | None = None) -> StudentDetailResult:
    return scan_student_detail(session, debug_dir=debug_dir)
