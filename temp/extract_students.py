"""students.json에서 육성 재화 관련 필드만 추출하여 students_materials.json으로 저장.

재료 ID는 names.json을 통해 이름으로 변환됩니다.
변환 실패 시 {"id": <id>, "name": null} 형태로 기록됩니다.
"""
from __future__ import annotations

import json
from pathlib import Path


def build_id_map(names_path: Path) -> dict[int, str]:
    """names.json → {id: name} 딕셔너리."""
    items: list[dict] = json.loads(names_path.read_text(encoding="utf-8"))
    return {item["id"]: item["name"] for item in items}


def resolve_ids(id_matrix: list[list[int]], id_map: dict[int, str]) -> list[list[dict]]:
    """[[id, ...], ...] → [[{"id": id, "name": name}, ...], ...]"""
    return [
        [{"id": item_id, "name": id_map.get(item_id)} for item_id in row]
        for row in id_matrix
    ]


def zip_material(
    material: list[list[int]],
    amount: list[list[int]],
    id_map: dict[int, str],
) -> list[list[dict]]:
    """재료 ID 행렬과 수량 행렬을 묶어 [{"id", "name", "amount"}, ...] 형태로 반환."""
    return [
        [
            {"id": item_id, "name": id_map.get(item_id), "amount": amt}
            for item_id, amt in zip(id_row, amt_row)
        ]
        for id_row, amt_row in zip(material, amount)
    ]


def extract(student: dict, id_map: dict[int, str]) -> dict:
    result: dict = {}

    for key in ("PathName", "DevName", "Name", "School", "Equipment", "WeaponType"):
        if key in student:
            result[key] = student[key]

    # 전용무기 강화 재료 종류
    weapon = student.get("Weapon")
    if weapon:
        result["WeaponStatLevelUpType"] = weapon.get("StatLevelUpType")

    # 애용품 강화 재료
    gear = student.get("Gear")
    if gear:
        mat    = gear.get("TierUpMaterial")
        amount = gear.get("TierUpMaterialAmount")
        result["Gear"] = {
            "TierUpMaterials": zip_material(mat, amount, id_map) if mat and amount else None,
        }

    # EX 스킬 강화 재료
    ex_mat = student.get("SkillExMaterial")
    ex_amt = student.get("SkillExMaterialAmount")
    if ex_mat and ex_amt:
        result["SkillExMaterials"] = zip_material(ex_mat, ex_amt, id_map)

    # 일반/강화/서브 스킬 강화 재료
    sk_mat = student.get("SkillMaterial")
    sk_amt = student.get("SkillMaterialAmount")
    if sk_mat and sk_amt:
        result["SkillMaterials"] = zip_material(sk_mat, sk_amt, id_map)

    return result


def main() -> None:
    src       = Path("data/students.json")
    names_src = Path("data/names.json")
    dst       = Path("data/students_materials.json")

    print(f"읽는 중: {names_src}")
    id_map = build_id_map(names_src)
    print(f"  아이템 {len(id_map)}종 로드")

    print(f"읽는 중: {src}")
    students: list[dict] = json.loads(src.read_text(encoding="utf-8"))
    print(f"  총 {len(students)}명")

    extracted = [extract(s, id_map) for s in students]

    # name이 None인 ID가 있으면 경고
    unknown: set[int] = set()
    for s in extracted:
        for group_key in ("SkillExMaterials", "SkillMaterials"):
            for row in s.get(group_key) or []:
                for entry in row:
                    if entry["name"] is None:
                        unknown.add(entry["id"])
        gear = s.get("Gear") or {}
        for row in gear.get("TierUpMaterials") or []:
            for entry in row:
                if entry["name"] is None:
                    unknown.add(entry["id"])
    if unknown:
        print(f"  [경고] names.json에 없는 ID {len(unknown)}개: {sorted(unknown)}")

    dst.write_text(json.dumps(extracted, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"저장 완료: {dst}  ({len(extracted)}명)")


if __name__ == "__main__":
    main()
