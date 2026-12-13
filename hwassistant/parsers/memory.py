"""Parsers for /proc/meminfo and `dmidecode -t memory`.

CRITICAL PRIVACY RULE: Serial numbers, asset tags, and part numbers are dropped
at parse time and never enter any returned structure.
"""

from __future__ import annotations

import re
from typing import Any

# Fields dropped unconditionally at parse time.
DROPPED_DMI_MEMORY_FIELDS = frozenset(
    {
        "serial number",
        "asset tag",
        "part number",
    }
)

SIZE_RE = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*(B|KB|KiB|MB|MiB|GB|GiB|TB|TiB)\b", re.IGNORECASE)
SPEED_RE = re.compile(r"(\d+)\s*(MT/s|MHz)", re.IGNORECASE)


def _to_mb(size_str: str | None) -> int | None:
    if not size_str:
        return None
    lower = size_str.strip().lower()
    if any(tok in lower for tok in ("no module", "not installed", "unknown", "none")):
        return 0
    match = SIZE_RE.match(size_str)
    if not match:
        return None
    val = float(match.group(1).replace(",", "."))
    unit = match.group(2).lower()
    if unit in ("gb", "gib"):
        return int(round(val * 1024))
    if unit in ("tb", "tib"):
        return int(round(val * 1024 * 1024))
    if unit in ("mb", "mib"):
        return int(round(val))
    if unit in ("kb", "kib"):
        return max(1, int(round(val / 1024)))
    if unit == "b":
        return max(0, int(round(val / (1024 * 1024))))
    return None


def _to_gb(size_str: str | None) -> float | None:
    mb = _to_mb(size_str)
    if mb is None:
        return None
    return round(mb / 1024.0, 2)


def _parse_speed(raw: str | None) -> int | None:
    if not raw:
        return None
    match = SPEED_RE.search(raw)
    return int(match.group(1)) if match else None


def parse_proc_meminfo(text: str) -> dict[str, Any]:
    """Parse /proc/meminfo into KiB and GiB values."""
    if not text.strip():
        return {}
    raw_kb: dict[str, int] = {}
    for line in text.splitlines():
        if ":" not in line:
            continue
        key, _, rest = line.partition(":")
        parts = rest.strip().split()
        if not parts:
            continue
        try:
            raw_kb[key.strip()] = int(parts[0])
        except ValueError:
            continue

    if "MemTotal" not in raw_kb:
        return {}

    def _gib(kb: int | None) -> float | None:
        if kb is None:
            return None
        return round(kb / (1024 * 1024), 2)

    mem_total_kb = raw_kb.get("MemTotal")
    mem_avail_kb = raw_kb.get("MemAvailable", raw_kb.get("MemFree"))
    mem_free_kb = raw_kb.get("MemFree")
    swap_total_kb = raw_kb.get("SwapTotal", 0)
    swap_free_kb = raw_kb.get("SwapFree", 0)

    return {
        "total_kib": mem_total_kb,
        "available_kib": mem_avail_kb,
        "free_kib": mem_free_kb,
        "swap_total_kib": swap_total_kb,
        "swap_free_kib": swap_free_kb,
        "total_gib": _gib(mem_total_kb),
        "available_gib": _gib(mem_avail_kb),
        "free_gib": _gib(mem_free_kb),
        "swap_total_gib": _gib(swap_total_kb),
        "swap_free_gib": _gib(swap_free_kb),
    }


def parse_dmidecode_memory(text: str) -> dict[str, Any]:
    """Parse `dmidecode -t memory` Type 16 (Array) and Type 17 (Devices).

    Drops Serial Number, Asset Tag, and Part Number at parse time.
    """
    if not text.strip():
        return {}

    arrays: list[dict[str, Any]] = []
    slots: list[dict[str, Any]] = []

    current_type: int | None = None
    current_fields: dict[str, str] = {}

    def _flush() -> None:
        nonlocal current_type, current_fields
        if current_type == 16:
            max_cap_raw = current_fields.get("maximum capacity")
            num_dev_raw = current_fields.get("number of devices")
            num_dev = int(num_dev_raw) if (num_dev_raw and num_dev_raw.isdigit()) else None
            arrays.append(
                {
                    "location": current_fields.get("location"),
                    "use": current_fields.get("use"),
                    "maximum_capacity_raw": max_cap_raw,
                    "maximum_capacity_gb": _to_gb(max_cap_raw),
                    "number_of_devices": num_dev,
                }
            )
        elif current_type == 17:
            size_raw = current_fields.get("size", "")
            size_mb = _to_mb(size_raw)
            populated = bool(size_mb and size_mb > 0)
            mem_type = current_fields.get("type")
            if mem_type and mem_type.lower() == "unknown":
                mem_type = None
            form_factor = current_fields.get("form factor")
            if form_factor and form_factor.lower() == "unknown":
                form_factor = None
            manufacturer = current_fields.get("manufacturer")
            if manufacturer and manufacturer.lower() in (
                "unknown",
                "not specified",
                "no dimm",
                "none",
                "",
            ):
                manufacturer = None

            slots.append(
                {
                    "locator": current_fields.get("locator")
                    or current_fields.get("bank locator")
                    or f"SLOT_{len(slots)}",
                    "populated": populated,
                    "size_mb": size_mb if populated else 0,
                    "size_gb": round(size_mb / 1024.0, 2) if (populated and size_mb) else 0.0,
                    "type": mem_type,
                    "form_factor": form_factor,
                    "speed_mts": _parse_speed(current_fields.get("speed")),
                    "configured_speed_mts": _parse_speed(
                        current_fields.get("configured memory speed")
                        or current_fields.get("configured clock speed")
                    ),
                    "manufacturer": manufacturer,
                }
            )
        current_type = None
        current_fields = {}

    handle_re = re.compile(r"^Handle\s+0x[0-9A-Fa-f]+,\s+DMI\s+type\s+(\d+),")
    for line in text.splitlines():
        m = handle_re.match(line.strip())
        if m:
            _flush()
            dmi_type = int(m.group(1))
            current_type = dmi_type if dmi_type in (16, 17) else None
            continue
        if current_type is None:
            continue
        if ":" in line:
            key, _, val = line.partition(":")
            norm_key = key.strip().lower()
            # Drop identifying fields at parse time.
            if norm_key in DROPPED_DMI_MEMORY_FIELDS:
                continue
            current_fields[norm_key] = val.strip()
    _flush()

    if not arrays and not slots:
        return {}

    # Prefer System Board / System Memory array if multiple exist.
    primary_array = next(
        (
            a
            for a in arrays
            if (a.get("use") or "").lower() == "system memory"
            or (a.get("location") or "").lower().startswith("system board")
        ),
        arrays[0] if arrays else None,
    )

    total_slots = (
        primary_array.get("number_of_devices")
        if primary_array and primary_array.get("number_of_devices") is not None
        else len(slots)
    )
    populated_slots = sum(1 for s in slots if s["populated"])
    installed_gb = round(sum(s["size_gb"] for s in slots if s["populated"]), 2)
    max_cap_gb = primary_array.get("maximum_capacity_gb") if primary_array else None

    return {
        "total_slots": total_slots,
        "populated_slots": populated_slots,
        "empty_slots": max(0, total_slots - populated_slots) if total_slots is not None else None,
        "installed_gb": installed_gb,
        "board_max_capacity_gb": max_cap_gb,
        "board_max_confidence": "low",
        "slots": slots,
    }
