"""Parser for allow-listed /sys/class/dmi/id/* files."""

from __future__ import annotations

from typing import Any

# Standard SMBIOS chassis type codes.
CHASSIS_TYPES: dict[str, str] = {
    "1": "Other",
    "2": "Unknown",
    "3": "Desktop",
    "4": "Low Profile Desktop",
    "6": "Mini Tower",
    "7": "Tower",
    "8": "Portable",
    "9": "Laptop",
    "10": "Notebook",
    "11": "Hand Held",
    "13": "All in One",
    "14": "Sub Notebook",
    "17": "Main Server Chassis",
    "23": "Rack Mount Chassis",
    "30": "Tablet",
    "31": "Convertible",
    "32": "Detachable",
}

PLACEHOLDER_STRINGS = frozenset(
    {
        "",
        "none",
        "n/a",
        "not specified",
        "to be filled by o.e.m.",
        "default string",
        "system product name",
        "system manufacturer",
    }
)


def _clean_dmi_val(raw: str | None) -> str | None:
    if raw is None:
        return None
    val = raw.strip()
    if val.lower() in PLACEHOLDER_STRINGS:
        return None
    return val


def parse_dmi_fields(raw_fields: dict[str, str]) -> dict[str, Any]:
    """Normalize allow-listed DMI field strings."""
    cleaned: dict[str, Any] = {}
    for key in (
        "sys_vendor",
        "product_name",
        "product_version",
        "board_vendor",
        "board_name",
        "bios_vendor",
        "bios_version",
        "bios_date",
    ):
        val = _clean_dmi_val(raw_fields.get(key))
        if val is not None:
            cleaned[key] = val

    chassis_code = (raw_fields.get("chassis_type") or "").strip()
    if chassis_code:
        cleaned["chassis_type_code"] = chassis_code
        cleaned["chassis_type"] = CHASSIS_TYPES.get(chassis_code, f"Type {chassis_code}")
    return cleaned
