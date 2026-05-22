"""
data/names.json과 icons/ 디렉토리를 기반으로 한 아이템 식별 모듈.

fuzzy_match_name : OCR 결과 텍스트를 알려진 아이템명으로 보정
match_icon       : 캡처된 아이콘 이미지로 아이템 식별 (선택적)

data/names.json 또는 icons/ 를 교체해도 load() 만 다시 호출하면 동작.
"""

import json
from pathlib import Path

import cv2
import numpy as np

from rapidfuzz import process, fuzz

from .config import (
    DATA_PATH, ICONS_DIR,
    FUZZY_THRESHOLD, ICON_MATCH_THRESHOLD, ICON_SIZE,
)

# ── 내부 상태 ────────────────────────────────────────────────────────────────

_names: dict[str, list[dict]] = {}       # category → [{id, name, icon, ...}]
_name_lists: dict[str, list[str]] = {}   # category → [name, ...]  (rapidfuzz용)
_icon_to_cat: dict[str, str] = {}        # icon_name → category
_icon_index: dict[str, dict[str, np.ndarray]] = {}  # category → {icon_name: img}

# ── 초기화 ───────────────────────────────────────────────────────────────────

def is_loaded() -> bool:
    """load()가 완료된 상태인지 확인."""
    return bool(_name_lists)


def load(data_path: Path = DATA_PATH, icons_dir: Path = ICONS_DIR) -> None:
    """앱 시작 시 한 번 호출. data_path/icons_dir 를 바꿔도 이 함수만 재호출하면 됨."""
    _load_names(data_path)
    _load_icons(icons_dir)


def _load_names(path: Path) -> None:
    global _names, _name_lists, _icon_to_cat
    data: list[dict] = json.loads(path.read_text(encoding="utf-8"))

    _names = {"아이템": [], "장비": []}
    for item in data:
        cat = item.get("category")
        if cat in _names:
            _names[cat].append(item)
        icon = item.get("icon", "")
        if icon:
            _icon_to_cat[icon] = cat

    _name_lists = {cat: [it["name"] for it in items] for cat, items in _names.items()}
    print(f"  [matcher] 이름 목록: 아이템 {len(_names['아이템'])}개, 장비 {len(_names['장비'])}개")


def _icon_cache_path(icons_dir: Path) -> Path:
    return icons_dir.parent / "icon_cache.npz"


def _icons_mtime(icons_dir: Path) -> float:
    """아이콘 폴더 내 파일 중 가장 최근 수정 시각."""
    mtimes = [p.stat().st_mtime for p in icons_dir.glob("*.webp")]
    return max(mtimes) if mtimes else 0.0


def _build_icon_index(icons_dir: Path) -> dict[str, dict[str, np.ndarray]]:
    """WebP 파일을 읽어 전처리된 그레이스케일 이미지 인덱스 반환."""
    index: dict[str, dict[str, np.ndarray]] = {"아이템": {}, "장비": {}}
    for webp in icons_dir.glob("*.webp"):
        cat = _icon_to_cat.get(webp.stem)
        if cat not in index:
            continue
        img = cv2.imread(str(webp), cv2.IMREAD_UNCHANGED)
        if img is None:
            continue
        if img.ndim == 3 and img.shape[2] == 4:
            alpha = img[:, :, 3:4].astype(np.float32) / 255.0
            rgb   = img[:, :, :3].astype(np.float32)
            white = np.full_like(rgb, 255.0)
            img   = (rgb * alpha + white * (1.0 - alpha)).astype(np.uint8)
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
        index[cat][webp.stem] = cv2.resize(gray, ICON_SIZE, interpolation=cv2.INTER_AREA)
    return index


def _load_icons(icons_dir: Path) -> None:
    global _icon_index
    _icon_index = {"아이템": {}, "장비": {}}

    if not icons_dir.exists():
        print("  [matcher] icons/ 폴더 없음 → 아이콘 매칭 비활성화")
        return

    cache_path = _icon_cache_path(icons_dir)
    current_mtime = _icons_mtime(icons_dir)

    # 캐시가 유효하면 로드
    if cache_path.exists():
        try:
            npz = np.load(str(cache_path), allow_pickle=False)
            cached_mtime = float(npz["mtime"])
            if cached_mtime >= current_mtime:
                for key in npz.files:
                    if key == "mtime":
                        continue
                    cat, stem = key.split("/", 1)
                    if cat in _icon_index:
                        _icon_index[cat][stem] = npz[key]
                counts = {k: len(v) for k, v in _icon_index.items()}
                print(f"  [matcher] 아이콘 캐시 로드: 아이템 {counts['아이템']}개, 장비 {counts['장비']}개")
                return
        except Exception:
            pass  # 캐시 손상 시 재빌드

    # 캐시 없거나 만료 → 재빌드 후 저장
    print("  [matcher] 아이콘 인덱스 빌드 중...", end="", flush=True)
    _icon_index = _build_icon_index(icons_dir)

    arrays: dict[str, np.ndarray] = {"mtime": np.array(current_mtime)}
    for cat, stems in _icon_index.items():
        for stem, img in stems.items():
            arrays[f"{cat}/{stem}"] = img
    np.savez_compressed(str(cache_path), **arrays)

    counts = {k: len(v) for k, v in _icon_index.items()}
    print(f" 완료 (아이템 {counts['아이템']}개, 장비 {counts['장비']}개, 캐시 저장됨)")


# ── 퍼지 이름 매칭 ────────────────────────────────────────────────────────────

def fuzzy_match_name(ocr_text: str, category: str) -> tuple[str, float] | None:
    """
    OCR 텍스트를 names.json 기준으로 보정.
    Returns (보정된_이름, 유사도_점수) or None (신뢰도 미달)
    """
    candidates = _name_lists.get(category)
    if not candidates or not ocr_text.strip():
        return None

    result = process.extractOne(ocr_text, candidates, scorer=fuzz.WRatio)
    if result is None:
        return None

    matched_name, score, _ = result
    if score < FUZZY_THRESHOLD:
        return None
    return matched_name, float(score)


# ── 아이콘 템플릿 매칭 ────────────────────────────────────────────────────────

def _circle_mask(gray: np.ndarray) -> np.ndarray:
    """원형 마스크로 배경(파란 원 밖) 제거 → 흰색으로 대체."""
    h, w = gray.shape
    mask = np.zeros((h, w), dtype=np.uint8)
    r = int(min(h, w) * 0.46)
    cv2.circle(mask, (w // 2, h // 2), r, 255, -1)
    result = np.full_like(gray, 255)
    result[mask == 255] = gray[mask == 255]
    return result


def match_icon(icon_img: np.ndarray, category: str) -> tuple[str, float] | None:
    """
    게임 화면에서 잘라낸 아이콘 이미지를 레퍼런스와 비교.

    icon_img : BGR 또는 GRAY np.ndarray
    Returns  : (icon_name, score) or None (신뢰도 미달 또는 인덱스 없음)

    ※ 아이콘 캡처 좌표가 설정되어 있어야 동작함.
    """
    index = _icon_index.get(category, {})
    if not index:
        return None

    # 전처리: 그레이스케일 → 리사이즈 → 원형 마스크(배경 제거)
    if len(icon_img.shape) == 3:
        icon_img = cv2.cvtColor(icon_img, cv2.COLOR_BGR2GRAY)
    query = _circle_mask(cv2.resize(icon_img, ICON_SIZE, interpolation=cv2.INTER_AREA))

    best_name: str | None = None
    best_score = -1.0
    for name, ref in index.items():
        # 동일 크기 템플릿 매칭 → 1x1 결과 행렬 = 유사도 점수
        score = float(cv2.matchTemplate(query, ref, cv2.TM_CCOEFF_NORMED)[0][0])
        if score > best_score:
            best_score = score
            best_name = name

    threshold = ICON_MATCH_THRESHOLD.get(category, 0.50)
    print(f"  [icon] best={best_name!r}  score={best_score:.4f}  threshold={threshold}")
    if best_score < threshold:
        return None
    return best_name, best_score


def icon_to_item(icon_name: str, category: str) -> dict | None:
    """icon_name → names.json 항목 반환."""
    for item in _names.get(category, []):
        if item.get("icon") == icon_name:
            return item
    return None
