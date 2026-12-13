"""Tool: get_sensors (/sys/class/hwmon/hwmon* temperatures and fans)."""

from __future__ import annotations

import os
from typing import Any

from hwassistant.parsers.sensors import parse_hwmon_device
from hwassistant.safety.runner import CommandRunner
from hwassistant.tools.base import ToolDefinition, ToolEnvelope


def run_get_sensors(
    runner: CommandRunner,
    _args: dict[str, str],
) -> ToolEnvelope:
    hwmon_dirs = runner.glob_files("/sys/class/hwmon/hwmon*")
    if not hwmon_dirs:
        return ToolEnvelope(
            tool="get_sensors",
            status="unsupported",
            data={"sensor_chips": [], "temperature_count": 0, "fan_count": 0},
            notes=["No hardware monitoring sensors found under /sys/class/hwmon (common in VMs)."],
            sources=["/sys/class/hwmon"],
            confidence="high",
            unknown_reasons=["unsupported_hardware"],
        )

    all_files = runner.glob_files("/sys/class/hwmon/hwmon*/*")
    grouped: dict[str, dict[str, str]] = {}
    for fpath in all_files:
        hwmon_id = os.path.basename(os.path.dirname(fpath))
        fname = os.path.basename(fpath)
        fres = runner.read_file(fpath)
        if fres.status == "ok":
            grouped.setdefault(hwmon_id, {})[fname] = fres.content

    chips: list[dict[str, Any]] = []
    total_temps = 0
    total_fans = 0
    for hwmon_id in sorted(grouped.keys()):
        parsed = parse_hwmon_device(hwmon_id, grouped[hwmon_id])
        if parsed["temperatures"] or parsed["fans"]:
            chips.append(parsed)
            total_temps += len(parsed["temperatures"])
            total_fans += len(parsed["fans"])

    if not chips:
        return ToolEnvelope(
            tool="get_sensors",
            status="unsupported",
            data={"sensor_chips": [], "temperature_count": 0, "fan_count": 0},
            notes=["hwmon directories exist, but no readable temperature or fan inputs were found."],
            sources=["/sys/class/hwmon"],
            confidence="medium",
            unknown_reasons=["unsupported_hardware"],
        )

    return ToolEnvelope(
        tool="get_sensors",
        status="ok",
        data={
            "sensor_chips": chips,
            "temperature_count": total_temps,
            "fan_count": total_fans,
        },
        notes=[],
        sources=["/sys/class/hwmon"],
        confidence="high",
    )


TOOL_DEFINITION = ToolDefinition(
    name="get_sensors",
    description=(
        "Read live hardware temperatures (degrees Celsius) and fan speeds (RPM) from /sys/class/hwmon."
    ),
    handler=run_get_sensors,
    cache_class="dynamic",
)
