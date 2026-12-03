import json
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path


LAB_MAPPING_NAME = "lab-mapping.json"
LAB_MAPPING_FIELDS = {
    "Stool-OccultBlood",
    "Sero-HBSAg",
    "Sero-AntiHBc",
    "Sero-AntiHBs",
    "Sero-AntiHAVIgM",
    "Sero-AntiHAVIgG",
}


class LabMappingError(ValueError):
    """An invalid local mapping or a result that cannot be mapped safely."""


@dataclass(frozen=True)
class LabItem:
    field: str
    name: str


def lab_item_name_key(name: str) -> str:
    return "".join(name.casefold().replace("-", "").split())


def _unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise LabMappingError("ไฟล์ lab-mapping.json มีคีย์ซ้ำ")
    return result


def read_lab_mapping(path: Path, reserved_codes: Collection[int]) -> dict[str, LabItem]:
    try:
        with path.open(encoding="utf-8-sig") as source:
            entries = json.load(source, object_pairs_hook=_unique_object)
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise LabMappingError("อ่านไฟล์ lab-mapping.json ไม่ได้") from None

    if not isinstance(entries, dict) or not entries.keys() <= LAB_MAPPING_FIELDS:
        raise LabMappingError("ไฟล์ lab-mapping.json มีคอลัมน์แล็บที่ไม่รองรับ")

    reserved = {str(code) for code in reserved_codes}
    mapping = {}
    for field, item in entries.items():
        if not isinstance(item, dict) or item.keys() != {"code", "name"}:
            raise LabMappingError(f"กรุณาระบุ code และ name สำหรับ {field} ใน lab-mapping.json")
        code, name = item["code"], item["name"]
        if not (
            isinstance(code, str) and code.isascii() and code.isdecimal() and code.strip("0")
            and isinstance(name, str) and lab_item_name_key(name)
        ):
            raise LabMappingError(f"รหัสและชื่อรายการตรวจของ {field} ใน lab-mapping.json ไม่ถูกต้อง")
        if code in reserved or code in mapping:
            raise LabMappingError("ไฟล์ lab-mapping.json มีรหัสแล็บซ้ำกับรายการอื่น")
        mapping[code] = LabItem(field, name)
    return mapping
