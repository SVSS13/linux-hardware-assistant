"""Parser for /sys/class/hwmon/hwmon* temperatures and fan speeds."""

from __future__ import annotations

import re
from typing import Any

TEMP_INPUT_RE = re.compile(r"^temp(\d+)_input$")
FAN_INPUT_RE = re.compile(r"^fan(\d+)_input$")


def _to_int(raw: str | None) -> int | None:
    if raw is None:
        return None
    try:
        return int(raw.strip())
    except ValueError:
        return None


def parse_hwmon_device(hwmon_id: str, files: dict[str, str]) -> dict[str, Any]:
    """Parse one hwmon device's temp*_input (millidegrees C) and fan*_input (RPM)."""
    chip_name = (files.get("name") or hwmon_id).strip()
    temperatures: list[dict[str, Any]] = []
    fans: list[dict[str, Any]] = []

    for fname, raw_val in sorted(files.items()):
        tm = TEMP_INPUT_RE.match(fname)
        if tm:
            idx = tm.group(1)
            milli_c = _to_int(raw_val)
            if milli_c is None:
                continue
            label = (files.get(f"temp{idx}_label") or f"temp{idx}").strip()
            max_milli = _to_int(files.get(f"temp{idx}_max"))
            crit_milli = _to_int(files.get(f"temp{idx}_crit"))
            temperatures.append(
                {
                    "label": label,
                    "temp_c": round(milli_c / 1000.0, 1),
                    "max_c": round(max_milli / 1000.0, 1) if max_milli is not None else None,
                    "crit_c": round(crit_milli / 1000.0, 1) if crit_milli is not None else None,
                }
            )
            continue

        fm = FAN_INPUT_RE.match(fname)
        if fm:
            idx = fm.group(1)
            rpm = _to_int(raw_val)
            if rpm is None:
                continue
            label = (files.get(f"fan{idx}_label") or f"fan{idx}").strip()
            fans.append({"label": label, "rpm": rpm})

    return {
        "hwmon_id": hwmon_id,
        "chip": chip_name,
        "temperatures": temperatures,
        "fans": fans,
    }
