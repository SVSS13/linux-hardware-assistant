"""Tool: get_memory (/proc/meminfo + dmidecode -t memory)."""

from __future__ import annotations

from typing import Any

from hwassistant.parsers.memory import parse_dmidecode_memory, parse_proc_meminfo
from hwassistant.safety.runner import CommandRunner
from hwassistant.tools.base import ToolDefinition, ToolEnvelope, UnknownReason

ENABLE_DMIDECODE_HINT = (
    "To enable RAM slot and max-capacity inspection, either install the narrow sudoers rule "
    "with `sudo visudo -f /etc/sudoers.d/hwassistant` (allowing only `/usr/sbin/dmidecode -t memory`), "
    "or capture a snapshot with `sudo /usr/sbin/dmidecode -t memory > snapshots/dmidecode_memory.txt` "
    "and pass `--dmidecode-file snapshots/dmidecode_memory.txt`."
)


def _compute_upgrade_if_available(dmi_mem: dict[str, Any]) -> dict[str, Any] | None:
    """Compute upgrade analysis via hwassistant.analysis.upgrade when available."""
    try:
        from hwassistant.analysis.upgrade import compute_memory_upgrade_analysis
    except ImportError:
        return None
    return compute_memory_upgrade_analysis(dmi_mem)


def run_get_memory(
    runner: CommandRunner,
    _args: dict[str, str],
) -> ToolEnvelope:
    data: dict[str, Any] = {}
    sources: list[str] = []
    notes: list[str] = []
    unknown_reasons: list[UnknownReason] = []

    meminfo_res = runner.read_file("/proc/meminfo")
    if meminfo_res.status == "ok":
        parsed_mem = parse_proc_meminfo(meminfo_res.content)
        if parsed_mem:
            data["meminfo"] = parsed_mem
            sources.append("/proc/meminfo")
    else:
        notes.append("/proc/meminfo could not be read.")

    dmi_res = runner.run_command("dmidecode_memory_sudo")
    if dmi_res.status == "ok":
        parsed_dmi = parse_dmidecode_memory(dmi_res.stdout)
        if parsed_dmi:
            data["dmi_memory"] = parsed_dmi
            if dmi_res.source_label == "snapshot":
                sources.append("dmidecode -t memory (snapshot)")
                age_s = dmi_res.metadata.get("snapshot_age_seconds")
                data["dmi_source"] = "snapshot"
                data["snapshot_age_seconds"] = age_s
                notes.append(
                    f"RAM slot data loaded from snapshot file (age: {age_s}s)."
                )
            else:
                sources.append("dmidecode -t memory")
                data["dmi_source"] = dmi_res.source_label
            notes.append(
                "Board maximum memory capacity from SMBIOS/DMI has LOW confidence "
                "(firmware tables are often inaccurate or absent in VMs); verify with vendor docs."
            )
            upgrade = _compute_upgrade_if_available(parsed_dmi)
            if upgrade is not None:
                data["upgrade_analysis"] = upgrade
        else:
            notes.append(
                "dmidecode returned no Type 16/17 memory tables (common in VMs or ARM boards)."
            )
            unknown_reasons.append("unsupported_hardware")
    elif dmi_res.status == "permission_denied":
        unknown_reasons.append("permission_denied")
        notes.append(
            "Could not read RAM slot layout, installed DIMM sizes/speeds, or board maximum capacity "
            "because `dmidecode -t memory` requires root privileges."
        )
        notes.append(ENABLE_DMIDECODE_HINT)
    elif dmi_res.status == "missing_tool":
        unknown_reasons.append("tool_missing")
        notes.append(
            "`dmidecode` is not installed, so RAM slot count, DIMM specs, and board max capacity are unavailable."
        )
    else:
        unknown_reasons.append("not_collectable")
        notes.append(
            f"Could not collect dmidecode memory tables (status: {dmi_res.status})."
        )

    has_meminfo = "meminfo" in data
    has_dmi = "dmi_memory" in data

    if has_meminfo and has_dmi:
        return ToolEnvelope(
            tool="get_memory",
            status="ok",
            data=data,
            notes=notes,
            sources=sources,
            confidence="high",
            unknown_reasons=[],
        )
    if has_meminfo and not has_dmi:
        return ToolEnvelope(
            tool="get_memory",
            status="partial",
            data=data,
            notes=notes,
            sources=sources,
            confidence="medium",
            unknown_reasons=unknown_reasons or ["not_collectable"],
        )
    if not has_meminfo and has_dmi:
        return ToolEnvelope(
            tool="get_memory",
            status="partial",
            data=data,
            notes=notes,
            sources=sources,
            confidence="medium",
            unknown_reasons=["not_collectable"],
        )

    final_status = (
        "permission_denied"
        if "permission_denied" in unknown_reasons
        else ("missing_tool" if "tool_missing" in unknown_reasons else "error")
    )
    return ToolEnvelope(
        tool="get_memory",
        status=final_status,
        data=data,
        notes=notes,
        sources=sources,
        confidence="low",
        unknown_reasons=unknown_reasons or ["not_collectable"],
    )


TOOL_DEFINITION = ToolDefinition(
    name="get_memory",
    description=(
        "Get installed RAM, available/free memory, swap, DIMM slot counts, "
        "per-slot stick size/type/speed, board max memory capacity, and upgrade analysis."
    ),
    handler=run_get_memory,
    cache_class="static",
)
