"""최소 입력값 → students_materials.json 포맷 딕셔너리 생성.

일반 학원: 오파츠 세트 + 수량 입력만으로 전체 재료 구조를 빌드합니다.
ETC 학원: 레벨별 아이템 목록을 그대로 pass-through합니다.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .rules import (
    ETC_PATH_NAMES,
    ETC_SCHOOLS,
    EX_SKILL_BD_AMOUNTS,
    EX_SKILL_OPAQUE_TIERS,
    SCHOOL_BD_BASE,
    SCHOOL_NOTE_BASE,
    SKILL_NOTE_AMOUNTS,
    SKILL_OPAQUE_TIERS,
    SKILL_TOME_AMOUNT,
    SKILL_TOME_LEVEL,
)


# ── 입력 데이터 클래스 ────────────────────────────────────────────────────────

@dataclass
class NormalStudentInputs:
    """일반 학원 학생 입력 (오파츠 사용)."""

    path_name: str
    dev_name: str
    name: str
    school: str
    equipment: list[str]        # 3개 슬롯
    weapon_type: str
    weapon_stat_level_up_type: str

    # ── EX 스킬 오파츠 ──
    ex_main_opaque_base: int | None   # 오파츠 세트 base ID, None=오파츠 없음
    ex_sub_opaque_base:  int | None   # None=서브 없음
    # {level: {tier_index: amount}}  tier_index: 0=T1, 1=T2, 2=T3, 3=T4
    ex_main_amounts: dict[int, dict[int, int]] = field(default_factory=dict)
    ex_sub_amounts:  dict[int, dict[int, int]] = field(default_factory=dict)

    # ── 스킬 오파츠 ──
    sk_main_opaque_base: int | None = None
    sk_sub_opaque_base:  int | None = None
    sk_main_amounts: dict[int, dict[int, int]] = field(default_factory=dict)
    sk_sub_amounts:  dict[int, dict[int, int]] = field(default_factory=dict)

    # ── Gear ──
    gear_special_id: int | None = None  # 5xxx 전용 아이템 ID, None=Gear 없음
    gear_special_amount: int = 0
    gear_t1_amount: int = 0             # 메인 오파츠 T1 수량
    gear_t2_amount: int = 0             # 메인 오파츠 T2 수량


@dataclass
class ETCStudentInputs:
    """ETC 학원 학생 입력 (자유 형식)."""

    path_name: str
    dev_name: str
    name: str
    school: str   # "ETC"
    equipment: list[str]
    weapon_type: str
    weapon_stat_level_up_type: str

    # 레벨별 아이템 목록 (각 item: {"id": int, "name": str, "amount": int})
    ex_skill_raw: list[list[dict]]   # index 0 = L2
    skill_raw:    list[list[dict]]   # index 0 = L2


# ── 내부 헬퍼 ─────────────────────────────────────────────────────────────────

def _item(item_id: int, amount: int, id_map: dict[int, str]) -> dict:
    return {"id": item_id, "name": id_map.get(item_id), "amount": amount}


def _build_ex_skill_level(
    level: int,
    bd_base: int,
    main_base: int | None,
    sub_base:  int | None,
    main_amounts: dict[int, dict[int, int]],
    sub_amounts:  dict[int, dict[int, int]],
    id_map: dict[int, str],
) -> list[dict]:
    """EX 스킬 한 레벨의 재료 목록 생성."""
    row: list[dict] = []

    # BD 항목 (높은 티어 먼저)
    bd_amts = EX_SKILL_BD_AMOUNTS[level]
    for ti in range(3, -1, -1):
        if bd_amts[ti] > 0:
            row.append(_item(bd_base + ti, bd_amts[ti], id_map))

    # 오파츠 (메인/서브가 동일한 세트이면 티어별 수량을 합산해 단일 emit)
    if main_base is not None and main_base == sub_base:
        combined: dict[int, int] = {}
        for ti in EX_SKILL_OPAQUE_TIERS[level]["main"]:
            combined[ti] = combined.get(ti, 0) + main_amounts.get(level, {}).get(ti, 0)
        for ti in EX_SKILL_OPAQUE_TIERS[level]["sub"]:
            combined[ti] = combined.get(ti, 0) + sub_amounts.get(level, {}).get(ti, 0)
        for ti in sorted(combined, reverse=True):
            if combined[ti] > 0:
                row.append(_item(main_base + ti, combined[ti], id_map))
    else:
        if main_base is not None:
            for ti in EX_SKILL_OPAQUE_TIERS[level]["main"]:
                amt = main_amounts.get(level, {}).get(ti, 0)
                if amt > 0:
                    row.append(_item(main_base + ti, amt, id_map))
        if sub_base is not None:
            for ti in EX_SKILL_OPAQUE_TIERS[level]["sub"]:
                amt = sub_amounts.get(level, {}).get(ti, 0)
                if amt > 0:
                    row.append(_item(sub_base + ti, amt, id_map))

    return row


def _build_skill_level(
    level: int,
    note_base: int,
    main_base: int | None,
    sub_base:  int | None,
    main_amounts: dict[int, dict[int, int]],
    sub_amounts:  dict[int, dict[int, int]],
    id_map: dict[int, str],
) -> list[dict]:
    """스킬 한 레벨의 재료 목록 생성."""
    row: list[dict] = []

    # Note 항목 (높은 티어 먼저)
    note_amts = SKILL_NOTE_AMOUNTS[level]
    for ti in range(3, -1, -1):
        if note_amts[ti] > 0:
            row.append(_item(note_base + ti, note_amts[ti], id_map))

    # 오파츠 (메인/서브가 동일한 세트이면 티어별 수량을 합산해 단일 emit)
    if main_base is not None and main_base == sub_base:
        combined: dict[int, int] = {}
        for ti in SKILL_OPAQUE_TIERS[level]["main"]:
            combined[ti] = combined.get(ti, 0) + main_amounts.get(level, {}).get(ti, 0)
        for ti in SKILL_OPAQUE_TIERS[level]["sub"]:
            combined[ti] = combined.get(ti, 0) + sub_amounts.get(level, {}).get(ti, 0)
        for ti in sorted(combined, reverse=True):
            if combined[ti] > 0:
                row.append(_item(main_base + ti, combined[ti], id_map))
    else:
        if main_base is not None:
            for ti in SKILL_OPAQUE_TIERS[level]["main"]:
                amt = main_amounts.get(level, {}).get(ti, 0)
                if amt > 0:
                    row.append(_item(main_base + ti, amt, id_map))
        if sub_base is not None:
            for ti in SKILL_OPAQUE_TIERS[level]["sub"]:
                amt = sub_amounts.get(level, {}).get(ti, 0)
                if amt > 0:
                    row.append(_item(sub_base + ti, amt, id_map))

    # L10: 전술교본 (tome) — ID 불명이므로 id_map 없이 직접 기록
    # 현재 데이터에서는 tome이 names.json에 없어 name=None 으로 저장됨
    if level == SKILL_TOME_LEVEL:
        row.append({"id": None, "name": "전술교본", "amount": SKILL_TOME_AMOUNT})

    return row


# ── 공개 빌더 ─────────────────────────────────────────────────────────────────

def build_normal_student(
    inp: NormalStudentInputs,
    id_map: dict[int, str],
) -> dict:
    """NormalStudentInputs → students_materials.json 학생 딕셔너리."""
    bd_base   = SCHOOL_BD_BASE.get(inp.school, 3030)
    note_base = SCHOOL_NOTE_BASE.get(inp.school, 4030)

    result: dict = {
        "PathName":              inp.path_name,
        "DevName":               inp.dev_name,
        "Name":                  inp.name,
        "School":                inp.school,
        "Equipment":             inp.equipment,
        "WeaponType":            inp.weapon_type,
        "WeaponStatLevelUpType": inp.weapon_stat_level_up_type,
    }

    # ── Gear ──
    if inp.gear_special_id is not None and inp.ex_main_opaque_base is not None:
        gear_row = [
            _item(inp.gear_special_id,            inp.gear_special_amount, id_map),
            _item(inp.ex_main_opaque_base + 0,    inp.gear_t1_amount,      id_map),
            _item(inp.ex_main_opaque_base + 1,    inp.gear_t2_amount,      id_map),
        ]
        result["Gear"] = {"TierUpMaterials": [gear_row]}

    # ── EX 스킬 ──
    ex_rows = []
    for lv in range(2, 6):
        row = _build_ex_skill_level(
            lv, bd_base,
            inp.ex_main_opaque_base, inp.ex_sub_opaque_base,
            inp.ex_main_amounts, inp.ex_sub_amounts,
            id_map,
        )
        ex_rows.append(row)
    result["SkillExMaterials"] = ex_rows

    # ── 스킬 ──
    sk_rows = []
    for lv in range(2, 11):
        row = _build_skill_level(
            lv, note_base,
            inp.sk_main_opaque_base, inp.sk_sub_opaque_base,
            inp.sk_main_amounts, inp.sk_sub_amounts,
            id_map,
        )
        sk_rows.append(row)
    result["SkillMaterials"] = sk_rows

    return result


def build_etc_student(
    inp: ETCStudentInputs,
    _id_map: dict[int, str],  # ETC는 이미 raw 딕셔너리에 name 포함
) -> dict:
    """ETCStudentInputs → students_materials.json 학생 딕셔너리."""
    result: dict = {
        "PathName":              inp.path_name,
        "DevName":               inp.dev_name,
        "Name":                  inp.name,
        "School":                inp.school,
        "Equipment":             inp.equipment,
        "WeaponType":            inp.weapon_type,
        "WeaponStatLevelUpType": inp.weapon_stat_level_up_type,
        "SkillExMaterials":      inp.ex_skill_raw,
        "SkillMaterials":        inp.skill_raw,
    }
    return result


def build_student(
    inp: NormalStudentInputs | ETCStudentInputs,
    id_map: dict[int, str],
) -> dict:
    """입력 타입을 판별해 적절한 빌더를 호출합니다."""
    if inp.school in ETC_SCHOOLS or inp.path_name in ETC_PATH_NAMES:
        assert isinstance(inp, ETCStudentInputs)
        return build_etc_student(inp, id_map)
    assert isinstance(inp, NormalStudentInputs)
    return build_normal_student(inp, id_map)
