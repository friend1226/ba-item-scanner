import cv2
import numpy as np

SIZE = (152, 120)

def _to_gray_white(img: np.ndarray) -> np.ndarray:
    """알파 채널 → 흰색 배경 합성 후 그레이스케일."""
    if img.ndim == 3 and img.shape[2] == 4:
        alpha = img[:, :, 3:4].astype(np.float32) / 255.0
        rgb   = img[:, :, :3].astype(np.float32)
        white = np.full_like(rgb, 255.0)
        img   = (rgb * alpha + white * (1.0 - alpha)).astype(np.uint8)
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img

def _circle_mask(gray: np.ndarray) -> np.ndarray:
    """원형 마스크로 배경(파란 원 밖) 제거 → 흰색으로 대체."""
    h, w = gray.shape
    mask = np.zeros((h, w), dtype=np.uint8)
    r = int(min(h, w) * 0.46)
    cv2.circle(mask, (w // 2, h // 2), r, 255, -1)
    result = np.full_like(gray, 255)
    result[mask == 255] = gray[mask == 255]
    return result

def match_two(query_path: str, ref_path: str, center_crop: float = 1.0) -> float:
    """
    center_crop: 0~1, 쿼리 중앙을 이 비율만큼 잘라낸 뒤 리사이즈 (1.0 = 크롭 없음)
    """
    query = cv2.imread(query_path, cv2.IMREAD_UNCHANGED)
    ref   = cv2.imread(ref_path,   cv2.IMREAD_UNCHANGED)

    if center_crop < 1.0:
        h, w = query.shape[:2]
        ch, cw = int(h * center_crop), int(w * center_crop)
        y0, x0 = (h - ch) // 2, (w - cw) // 2
        query = query[y0:y0+ch, x0:x0+cw]

    q = _circle_mask(cv2.resize(_to_gray_white(query), SIZE, interpolation=cv2.INTER_AREA))
    r = cv2.resize(_to_gray_white(ref), SIZE, interpolation=cv2.INTER_AREA)

    cv2.imwrite(f"temp/q_processed_{int(center_crop*100):03d}.png", q)

    score = float(cv2.matchTemplate(q, r, cv2.TM_CCOEFF_NORMED)[0][0])
    print(f"  center_crop={center_crop:.2f}  score={score:.4f}")
    return score

match_two("debug/frame_000_icon_equip.png", "data/icons_full/equipment_icon_weaponexpgrowtha_2.webp", center_crop=0.94)
