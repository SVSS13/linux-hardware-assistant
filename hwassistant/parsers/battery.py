"""Parser for /sys/class/power_supply/BAT* sysfs attributes."""

from __future__ import annotations

from typing import Any


def _to_int(val: str | None) -> int | None:
    if val is None:
        return None
    s = val.strip()
    if not s:
        return None
    try:
        return int(s)
    except ValueError:
        return None


def parse_battery_fields(name: str, fields: dict[str, str]) -> dict[str, Any]:
    """Normalize sysfs readings for a single battery (e.g. BAT0)."""
    status = fields.get("status", "").strip() or None
    capacity = _to_int(fields.get("capacity"))
    cycle_count = _to_int(fields.get("cycle_count"))
    if cycle_count is not None and cycle_count < 0:
        cycle_count = None

    energy_full = _to_int(fields.get("energy_full"))
    energy_design = _to_int(fields.get("energy_full_design"))
    charge_full = _to_int(fields.get("charge_full"))
    charge_design = _to_int(fields.get("charge_full_design"))

    health_percent: float | None = None
    if energy_full is not None and energy_design and energy_design > 0:
        health_percent = round((energy_full / energy_design) * 100.0, 1)
    elif charge_full is not None and charge_design and charge_design > 0:
        health_percent = round((charge_full / charge_design) * 100.0, 1)

    return {
        "name": name,
        "status": status,
        "capacity_percent": capacity,
        "health_percent": health_percent,
        "energy_full_wh": round(energy_full / 1_000_000, 2) if energy_full is not None else None,
        "energy_design_wh": round(energy_design / 1_000_000, 2) if energy_design is not None else None,
        "cycle_count": cycle_count,
        "manufacturer": (fields.get("manufacturer") or "").strip() or None,
        "model_name": (fields.get("model_name") or "").strip() or None,
    }
