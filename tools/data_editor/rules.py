"""고정 상수 및 학원·재료 매핑 테이블.

모든 값은 data/student_skill_ex.json, data/student_skill.json, data/names.json에서
도출되었으며 직접 수정 시 해당 JSON 파일과 일치시켜야 합니다.
"""
from __future__ import annotations

# ── 학원 ─────────────────────────────────────────────────────────────────────

SCHOOLS: list[str] = [
    "Abydos", "Arius", "ETC", "Gehenna", "Hyakkiyako",
    "Millennium", "RedWinter", "SRT", "Sakugawa",
    "Shanhaijing", "Tokiwadai", "Trinity", "Valkyrie",
]

# ETC 학원: 오파츠 없이 여러 학원 BD/Note를 레벨별로 자유 조합
ETC_SCHOOLS: set[str] = {"ETC"}

# School 값과 무관하게 ETC 방식으로 취급할 PathName 목록
# (콜라보 캐릭터 등 학원 소속은 유지하되 재료 입력은 ETC 자유 형식)
ETC_PATH_NAMES: set[str] = {
    "Misaka_Mikoto",    # 미사카 미코토 (Tokiwadai) - 초전자포 콜라보
    "Shokuhou_Misaki",  # 쇼쿠호 미사키 (Tokiwadai) - 초전자포 콜라보
    "Saten_Ruiko",      # 사텐 루이코 (Sakugawa) - 초전자포 콜라보
}

# School → BD base ID (3x00); +0~+3 = 기초/일반/상급/최상급
SCHOOL_BD_BASE: dict[str, int] = {
    "Hyakkiyako":  3000,
    "RedWinter":   3010,
    "Trinity":     3020,
    "Gehenna":     3030,
    "Abydos":      3040,
    "Millennium":  3050,
    "Arius":       3060,
    "Shanhaijing": 3070,
    "Tokiwadai":   3070,
    "Valkyrie":    3080,
    "Sakugawa":    3080,
    "SRT":         3080,
}

# School → Note base ID (4x00); +0~+3 = 기초/일반/상급/최상급
SCHOOL_NOTE_BASE: dict[str, int] = {
    k: v + 1000 for k, v in SCHOOL_BD_BASE.items()
}

# ── 오파츠 세트 ───────────────────────────────────────────────────────────────
# (base_id, 한국어 세트명)  id+0=T1(조각), id+1=T2(파손), id+2=T3(마모/수리), id+3=T4(온전)
OPAQUE_SETS: list[tuple[int, str]] = [
    (100, "네브라 디스크"),
    (110, "파에스토스 원반"),
    (120, "볼프세크"),
    (130, "님루드 렌즈"),
    (140, "만드라고라"),
    (150, "로혼치 사본"),
    (160, "에테르"),
    (170, "안티키테라 장치"),
    (180, "보이니치 사본"),
    (190, "수정 하니와"),
    (200, "토템폴"),
    (210, "고대 전지"),
    (220, "황금 양털"),
    (230, "머리가 자라는 인형"),
    (240, "디스코 콜간테"),
    (250, "아틀란티스 메달"),
    (260, "로마 12면체"),
    (270, "킴바야 유물"),
    (280, "이스탄불 로켓"),
    (290, "위니페소키 스톤"),
]

OPAQUE_BASE_IDS: list[int] = [base for base, _ in OPAQUE_SETS]
OPAQUE_LABEL_MAP: dict[int, str] = {base: name for base, name in OPAQUE_SETS}

# ── 무기 ─────────────────────────────────────────────────────────────────────

WEAPON_TYPES: list[str] = [
    "AR", "FT", "GL", "HG", "MG", "MT", "RG", "RL", "SG", "SMG", "SR",
]

WEAPON_STAT_LEVEL_UP_TYPES: list[str] = ["Standard", "LateBloom", "Premature"]

# 무기 타입 → EXP 1.5배 보너스 재료 세트 base ID 목록
#   스프링(10): SMG/SG/HG/FT  해머(20): AR/GL/RL  총열(30): MG/SR/MT/RG  공이(40): 전체
WEAPON_BONUS_SETS: dict[str, list[int]] = {
    "SMG": [10, 40], "SG": [10, 40], "HG": [10, 40], "FT": [10, 40],
    "AR":  [20, 40], "GL": [20, 40], "RL": [20, 40],
    "MG":  [30, 40], "SR": [30, 40], "MT": [30, 40], "RG": [30, 40],
}

# ── 장비 슬롯 ─────────────────────────────────────────────────────────────────

EQUIPMENT_SLOTS: list[str] = [
    "Hat", "Hairpin", "Watch",
    "Badge", "Bag", "Charm",
    "Gloves", "Necklace", "Shoes",
]

# ── EX 스킬 강화 재료 패턴 (student_skill_ex.json 기반) ───────────────────────

# 레벨별 고정 BD 수량. 인덱스 0=T1(기초), 1=T2(일반), 2=T3(상급), 3=T4(최상급)
EX_SKILL_BD_AMOUNTS: dict[int, list[int]] = {
    2: [12,  0,  0, 0],
    3: [18, 12,  0, 0],
    4: [ 0, 18, 12, 0],
    5: [ 0,  0, 18, 8],
}

# 레벨별 등장하는 오파츠 티어 인덱스
# 각 레벨에서 main 최대 1개 티어, sub 최대 1개 티어만 사용
# main: 메인 오파츠 세트, sub: 서브 오파츠 세트
EX_SKILL_OPAQUE_TIERS: dict[int, dict[str, list[int]]] = {
    2: {"main": [0], "sub": []},
    3: {"main": [1], "sub": [0]},
    4: {"main": [2], "sub": [1]},
    5: {"main": [3], "sub": [2]},
}

# ── 스킬 강화 재료 패턴 (student_skill.json 기반) ────────────────────────────

# 레벨별 고정 Note 수량
SKILL_NOTE_AMOUNTS: dict[int, list[int]] = {
    2:  [ 5,  0,  0,  0],
    3:  [ 8,  0,  0,  0],
    4:  [12,  5,  0,  0],
    5:  [ 0,  8,  0,  0],
    6:  [ 0, 12,  5,  0],
    7:  [ 0,  0,  8,  0],
    8:  [ 0,  0, 12,  8],
    9:  [ 0,  0,  0, 12],
    10: [ 0,  0,  0,  0],
}

# 레벨별 등장하는 오파츠 티어 인덱스
# 각 레벨에서 main 최대 1개 티어, sub 최대 1개 티어만 사용
SKILL_OPAQUE_TIERS: dict[int, dict[str, list[int]]] = {
    2:  {"main": [],  "sub": []},
    3:  {"main": [],  "sub": []},
    4:  {"main": [0], "sub": []},
    5:  {"main": [1], "sub": [0]},
    6:  {"main": [1], "sub": [0]},
    7:  {"main": [2], "sub": [1]},
    8:  {"main": [3], "sub": [2]},
    9:  {"main": [3], "sub": [2]},
    10: {"main": [],  "sub": []},
}

# L10에서 전술교본(tome) 1개 소비 (ID는 names.json에 없어 별도 처리)
SKILL_TOME_LEVEL = 10
SKILL_TOME_AMOUNT = 1
