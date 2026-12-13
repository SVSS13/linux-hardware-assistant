"""Tool: get_cpu (lscpu -J with /proc/cpuinfo fallback)."""

from __future__ import annotations

from hwassistant.parsers.cpu import parse_lscpu_json, parse_proc_cpuinfo
from hwassistant.safety.runner import CommandRunner
from hwassistant.tools.base import ToolDefinition, ToolEnvelope


def run_get_cpu(
    runner: CommandRunner,
    _args: dict[str, str],
) -> ToolEnvelope:
    sources: list[str] = []
    notes: list[str] = []
    unknown_reasons: list[str] = []

    lscpu_res = runner.run_command("lscpu_json")
    if lscpu_res.status == "ok":
        parsed = parse_lscpu_json(lscpu_res.stdout)
        if parsed and (parsed.get("model_name") or parsed.get("logical_threads")):
            sources.append("lscpu -J")
            # Fill missing model_name from /proc/cpuinfo if needed (e.g. non-English lscpu or ARM).
            if not parsed.get("model_name"):
                cpuinfo_res = runner.read_file("/proc/cpuinfo")
                if cpuinfo_res.status == "ok":
                    fallback = parse_proc_cpuinfo(cpuinfo_res.content)
                    if fallback.get("model_name"):
                        parsed["model_name"] = fallback["model_name"]
                        sources.append("/proc/cpuinfo")
            return ToolEnvelope(
                tool="get_cpu",
                status="ok",
                data=parsed,
                notes=notes,
                sources=sources,
                confidence="high",
            )
        notes.append("lscpu -J returned unparseable output; falling back to /proc/cpuinfo.")
    elif lscpu_res.status == "missing_tool":
        notes.append("lscpu is not installed; fell back to /proc/cpuinfo.")
        unknown_reasons.append("tool_missing")
    else:
        notes.append(f"lscpu failed ({lscpu_res.status}); fell back to /proc/cpuinfo.")

    cpuinfo_res = runner.read_file("/proc/cpuinfo")
    if cpuinfo_res.status == "ok":
        parsed = parse_proc_cpuinfo(cpuinfo_res.content)
        if parsed:
            sources.append("/proc/cpuinfo")
            uname_res = runner.run_command("uname_info")
            if uname_res.status == "ok":
                parts = uname_res.stdout.strip().split()
                if len(parts) >= 3:
                    parsed["architecture"] = parts[2]
                    sources.append("uname -s -r -m")
            return ToolEnvelope(
                tool="get_cpu",
                status="partial" if lscpu_res.status == "missing_tool" else "ok",
                data=parsed,
                notes=notes,
                sources=sources,
                confidence="medium",
                unknown_reasons=["tool_missing"] if lscpu_res.status == "missing_tool" else [],
            )

    return ToolEnvelope(
        tool="get_cpu",
        status="missing_tool" if lscpu_res.status == "missing_tool" else "error",
        data={},
        notes=notes + ["Could not read CPU information from lscpu or /proc/cpuinfo."],
        sources=sources,
        confidence="low",
        unknown_reasons=["tool_missing"] if lscpu_res.status == "missing_tool" else ["not_collectable"],
    )


TOOL_DEFINITION = ToolDefinition(
    name="get_cpu",
    description=(
        "Get CPU model, architecture, sockets, physical cores, logical threads, "
        "clock speeds (MHz), cache sizes, and key feature flags (virtualization, AVX2, AVX-512)."
    ),
    handler=run_get_cpu,
    cache_class="static",
)
