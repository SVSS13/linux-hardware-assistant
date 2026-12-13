"""Tool: get_battery (/sys/class/power_supply/BAT*)."""

from __future__ import annotations

import os
from typing import Any

from hwassistant.parsers.battery import parse_battery_fields
from hwassistant.safety.runner import CommandRunner
from hwassistant.tools.base import ToolDefinition, ToolEnvelope

BATTERY_ATTRS = (
    "status",
    "capacity",
    "energy_full",
    "energy_full_design",
    "charge_full",
    "charge_full_design",
    "cycle_count",
    "manufacturer",
    "model_name",
)


def run_get_battery(
    runner: CommandRunner,
    _args: dict[str, str],
) -> ToolEnvelope:
    bat_dirs = runner.glob_files("/sys/class/power_supply/BAT*")
    if not bat_dirs:
        return ToolEnvelope(
            tool="get_battery",
            status="unsupported",
            data={"battery_count": 0, "batteries": []},
            notes=["No battery detected under /sys/class/power_supply/BAT* (e.g. desktop or VM)."],
            sources=["/sys/class/power_supply"],
            confidence="high",
            unknown_reasons=["unsupported_hardware"],
        )

    batteries: list[dict[str, Any]] = []
    sources: list[str] = []
    for bdir in bat_dirs:
        name = os.path.basename(bdir.rstrip("/"))
        fields: dict[str, str] = {}
        for attr in BATTERY_ATTRS:
            res = runner.read_file(f"/sys/class/power_supply/{name}/{attr}")
            if res.status == "ok":
                fields[attr] = res.content
        if fields:
            batteries.append(parse_battery_fields(name, fields))
            sources.append(f"/sys/class/power_supply/{name}")

    if not batteries:
        return ToolEnvelope(
            tool="get_battery",
            status="unsupported",
            data={"battery_count": 0, "batteries": []},
            notes=["Battery directory present but no readable attributes found."],
            sources=sources,
            confidence="low",
            unknown_reasons=["unsupported_hardware"],
        )

    return ToolEnvelope(
        tool="get_battery",
        status="ok",
        data={"battery_count": len(batteries), "batteries": batteries},
        notes=[],
        sources=sources,
        confidence="high",
    )


TOOL_DEFINITION = ToolDefinition(
    name="get_battery",
    description=(
        "Get laptop battery charging status, current charge percentage, "
        "battery health percentage (energy_full vs design), and cycle count."
    ),
    handler=run_get_battery,
    cache_class="dynamic",
)
