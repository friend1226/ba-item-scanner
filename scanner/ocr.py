from __future__ import annotations

import re
from dataclasses import dataclass, field

import cv2
import numpy as np

from . import matcher
from .capture import FrameBuffer
from .config import (
    MIN_CONF_CATEGORY, MIN_CONF_NAME, MIN_CONF_AMOUNT,
    VALID_CATEGORIES, ICON_OCR_CONF_MAX,
)
_AMOUNT_CLEAN = re.compile(r"[^0-9]")

_reader = None


def _gpu_available() -> bool:
    try:
        import torch
        return torch.cuda.is_available()
    except ImportError:
        return False


def init(gpu: bool | None = None) -> None:
    """EasyOCR Reader 초기화 (앱 시작 시 한 번만 호출).

    gpu=None (기본값): CUDA 사용 가능 여부를 자동 감지.
    """
    global _reader
    import easyocr

    use_gpu = _gpu_available() if gpu is None else gpu
    device = "GPU" if use_gpu else "CPU"
    print(f"OCR 모델 로딩 중... ({device})", end="", flush=True)
    _reader = easyocr.Reader(["ko", "en"], gpu=use_gpu)
    print(" 완료")


def _reader_instance():
    if _reader is None:
        raise RuntimeError("ocr.init() 을 먼저 호출하세요.")
    return _reader


# ──────────────────────────── 전처리 ────────────────────────────


def _upscale(img: np.ndarray, target_h: int) -> np.ndarray:
    h = img.shape[0]
    if h >= target_h:
        return img
    scale = target_h / h
    return cv2.resize(img, (0, 0), fx=scale, fy=scale, interpolation=cv2.INTER_LANCZOS4)


def preprocess_category(img: np.ndarray) -> np.ndarray:
    return _upscale(img, 60)


def preprocess_name(img: np.ndarray) -> np.ndarray:
    return _upscale(img, 150)


def preprocess_amount(img: np.ndarray) -> np.ndarray:
    return _upscale(img, 60)


# ──────────────────────────── 결과 ────────────────────────────

@dataclass
class OcrResult:
    category:     str
    name:         str
    amount:       int
    confidence:   float = 0.0
    raw_name:     str   = field(default="", repr=False)
    raw_amount:   str   = field(default="", repr=False)
    match_method: str   = field(default="ocr", repr=False)  # "ocr" | "fuzzy" | "icon"


# ──────────────────────────── 인식 ────────────────────────────


def _best_text(results: list, min_conf: float) -> tuple[str, float]:
    """(이어붙인 텍스트, 평균 신뢰도) 반환."""
    filtered = [r for r in results if r[2] >= min_conf]
    if not filtered:
        return "", 0.0
    # y 좌표 기준 정렬 (여러 줄 대응)
    filtered.sort(key=lambda r: r[0][0][1])
    text = " ".join(r[1] for r in filtered)
    conf = sum(r[2] for r in filtered) / len(filtered)
    return text.strip(), conf


def _debug_save(img: np.ndarray, path: str) -> None:
    cv2.imwrite(path, img)


def _debug_log(label: str, raw_results: list) -> None:
    if not raw_results:
        print(f"    {label}: (없음)")
        return
    for _, text, conf in raw_results:
        print(f"    {label}: {text!r}  conf={conf:.3f}")


def recognize(
    buf: FrameBuffer,
    debug_prefix: str | None = None,
    known_category: str | None = None,
) -> OcrResult | None:
    """FrameBuffer 1개 → OcrResult. 빈 슬롯이면 None 반환.

    debug_prefix:    지정 시 전처리 이미지를 저장하고 원시 OCR 결과를 출력.
    known_category:  이미 알고 있는 카테고리. 지정 시 카테고리 OCR을 생략.
    """
    reader = _reader_instance()
    dbg = debug_prefix is not None

    # ── 카테고리 ──
    if known_category is not None:
        category = known_category
    else:
        cat_img  = preprocess_category(buf.category)
        if dbg:
            _debug_save(cat_img, f"{debug_prefix}_pre_category.png")
        cat_res  = reader.readtext(cat_img, detail=1)
        if dbg:
            _debug_log("category", cat_res)
        cat_text, _ = _best_text(cat_res, MIN_CONF_CATEGORY)
        cat_text = cat_text.strip()

        category = None
        for valid in VALID_CATEGORIES:
            if valid in cat_text:
                category = valid
                break
        if category is None:
            if dbg:
                print(f"    → 카테고리 인식 실패 (raw: {cat_text!r})")
            return None  # 빈 슬롯 또는 인식 불가

    # ── 이름 / 수량 버퍼 선택 ──
    if category == "아이템":
        name_buf, amt_buf = buf.item_name, buf.item_amount
    else:
        name_buf, amt_buf = buf.equip_name, buf.equip_amount

    # ── 이름 ──
    name_img = preprocess_name(name_buf)
    if dbg:
        _debug_save(name_img, f"{debug_prefix}_pre_name.png")
    name_res = reader.readtext(name_img, detail=1)
    if dbg:
        _debug_log("name", name_res)
    raw_name, conf = _best_text(name_res, MIN_CONF_NAME)
    name = re.sub(r"\s+", " ", raw_name).strip()

    if not name:
        return None

    # ── 이름 보정: 아이콘 매칭 → 퍼지 매칭 → OCR 원문 순 우선순위 ──
    match_method = "ocr"

    if matcher.is_loaded():
        # 1순위: 아이콘 템플릿 매칭 (OCR 신뢰도가 낮을 때만, 캡처 영역이 설정돼 있을 때만 유효)
        icon_buf = buf.icon_item if category == "아이템" else buf.icon_equip
        if icon_buf is not None and conf < ICON_OCR_CONF_MAX:
            icon_result = matcher.match_icon(icon_buf, category)
            if icon_result:
                icon_name, _ = icon_result
                item = matcher.icon_to_item(icon_name, category)
                if item:
                    name = item["name"]
                    match_method = "icon"

        # 2순위: 퍼지 이름 매칭 (아이콘 매칭 실패 시)
        if match_method == "ocr":
            fuzzy_result = matcher.fuzzy_match_name(name, category)
            if fuzzy_result:
                name, _ = fuzzy_result
                match_method = "fuzzy"

    # ── 수량 ──
    amt_img = preprocess_amount(amt_buf)
    if dbg:
        _debug_save(amt_img, f"{debug_prefix}_pre_amount.png")
    amt_res = reader.readtext(amt_img, detail=1, allowlist="0123456789x,")
    if dbg:
        _debug_log("amount", amt_res)
    raw_amt, _ = _best_text(amt_res, MIN_CONF_AMOUNT)
    digits = _AMOUNT_CLEAN.sub("", raw_amt.lstrip("x"))
    try:
        amount = int(digits)
    except ValueError:
        amount = 0

    return OcrResult(
        category=category,
        name=name,
        amount=amount,
        confidence=conf,
        raw_name=raw_name,
        raw_amount=raw_amt,
        match_method=match_method,
    )


def batch_recognize(
    frames: list[FrameBuffer],
    debug_dir: str | None = None,
) -> list[OcrResult]:
    """프레임 목록 → OcrResult 목록 (빈 슬롯 제외).

    카테고리는 첫 번째 성공 프레임에서 한 번만 OCR하고 이후 프레임에 재사용.
    """
    results = []
    known_category: str | None = None
    for i, buf in enumerate(frames):
        prefix = f"{debug_dir}/frame_{i:03d}" if debug_dir else None
        if prefix:
            print(f"\n  [DEBUG] frame {i:03d}")
        result = recognize(buf, debug_prefix=prefix, known_category=known_category)
        if result is None:
            continue
        if known_category is None:
            known_category = result.category
        results.append(result)
    return results
