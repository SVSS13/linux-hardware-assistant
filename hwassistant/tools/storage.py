"""Tool: get_storage (lsblk -J -b + /sys/block/*/queue/rotational)."""

from __future__ import annotations

import json

from hwassistant.parsers.storage import parse_lsblk_json
from hwassistant.safety.allowlist import ToolCallValidationError, validate_block_device_name
from hwassistant.safety.runner import CommandRunner
from hwassistant.tools.base import ToolDefinition, ToolEnvelope


def run_get_storage(
    runner: CommandRunner,
    _args: dict[str, str],
) -> ToolEnvelope:
    sources: list[str] = []
    notes: list[str] = []

    lsblk_res = runner.run_command("lsblk_json")
    if lsblk_res.status == "missing_tool":
        return ToolEnvelope(
            tool="get_storage",
            status="missing_tool",
            data={},
            notes=["`lsblk` is not installed; storage devices could not be inspected."],
            sources=[],
            confidence="low",
            unknown_reasons=["tool_missing"],
        )
    if lsblk_res.status != "ok":
        return ToolEnvelope(
            tool="get_storage",
            status="error",
            data={},
            notes=[f"lsblk failed with status {lsblk_res.status}."],
            sources=[],
            confidence="low",
            unknown_reasons=["not_collectable"],
        )

    sources.append("lsblk -J -b -o NAME,MODEL,SIZE,TYPE,ROTA,TRAN,MOUNTPOINTS")

    # Collect disk names from lsblk so we only query /sys/block/<name>/queue/rotational
    # for validated device names present in the system listing.
    rotational_overrides: dict[str, bool] = {}
    known_names: list[str] = []
    try:
        raw_payload = json.loads(lsblk_res.stdout)
        for dev in raw_payload.get("blockdevices", []):
            if isinstance(dev, dict) and str(dev.get("type", "")).lower() in ("disk", ""):
                dname = str(dev.get("name", "")).strip()
                if dname:
                    known_names.append(dname)
    except json.JSONDecodeError:
        return ToolEnvelope(
            tool="get_storage",
            status="error",
            data={},
            notes=["lsblk returned malformed JSON output."],
            sources=sources,
            confidence="low",
            unknown_reasons=["not_collectable"],
        )

    sys_rot_used = False
    for dname in known_names:
        try:
            safe_name = validate_block_device_name(
                dname,
                known_devices=known_names,
                blocked_log=runner.blocked_log,
            )
        except ToolCallValidationError:
            continue
        fres = runner.read_file(f"/sys/block/{safe_name}/queue/rotational")
        if fres.status == "ok":
            val = fres.content.strip()
            if val in ("0", "1"):
                rotational_overrides[safe_name] = val == "1"
                sys_rot_used = True

    if sys_rot_used:
        sources.append("/sys/block/*/queue/rotational")

    parsed = parse_lsblk_json(lsblk_res.stdout, rotational_overrides=rotational_overrides)
    if not parsed:
        return ToolEnvelope(
            tool="get_storage",
            status="error",
            data={},
            notes=["Could not parse block device entries from lsblk output."],
            sources=sources,
            confidence="low",
            unknown_reasons=["not_collectable"],
        )

    return ToolEnvelope(
        tool="get_storage",
        status="ok",
        data=parsed,
        notes=notes,
        sources=sources,
        confidence="high",
    )


TOOL_DEFINITION = ToolDefinition(
    name="get_storage",
    description=(
        "List storage disks (NVMe SSD, SATA SSD, HDD, eMMC), models, sizes in GB/GiB, "
        "transport interfaces, rotational flags, and mountpoints."
    ),
    handler=run_get_storage,
    cache_class="static",
)
