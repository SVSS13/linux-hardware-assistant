"""Tool: get_board (allow-listed /sys/class/dmi/id/* files only)."""

from __future__ import annotations

from hwassistant.parsers.dmi import parse_dmi_fields
from hwassistant.safety.registry import ALLOWED_DMI_FILES
from hwassistant.safety.runner import CommandRunner
from hwassistant.tools.base import ToolDefinition, ToolEnvelope


def run_get_board(
    runner: CommandRunner,
    _args: dict[str, str],
) -> ToolEnvelope:
    raw: dict[str, str] = {}
    sources: list[str] = []
    for fname in sorted(ALLOWED_DMI_FILES):
        fpath = f"/sys/class/dmi/id/{fname}"
        res = runner.read_file(fpath)
        if res.status == "ok" and res.content.strip():
            raw[fname] = res.content
            sources.append(fpath)

    if not raw:
        return ToolEnvelope(
            tool="get_board",
            status="unsupported",
            data={},
            notes=[
                "Motherboard and BIOS DMI files under /sys/class/dmi/id/ are unavailable "
                "(common in virtual machines and ARM single-board computers)."
            ],
            sources=[],
            confidence="medium",
            unknown_reasons=["unsupported_hardware"],
        )

    parsed = parse_dmi_fields(raw)
    return ToolEnvelope(
        tool="get_board",
        status="ok",
        data=parsed,
        notes=[],
        sources=["/sys/class/dmi/id/*"],
        confidence="high",
    )


TOOL_DEFINITION = ToolDefinition(
    name="get_board",
    description=(
        "Get motherboard vendor and model, system vendor/product, BIOS vendor/version/date, "
        "and chassis type (excludes serial numbers and UUIDs)."
    ),
    handler=run_get_board,
    cache_class="static",
)
