"""Tool: get_system_overview."""

from __future__ import annotations

from typing import Any

from hwassistant.parsers.dmi import parse_dmi_fields
from hwassistant.parsers.os_release import parse_os_release, parse_uname
from hwassistant.safety.registry import ALLOWED_DMI_FILES
from hwassistant.safety.runner import CommandRunner
from hwassistant.tools.base import ToolDefinition, ToolEnvelope


def run_get_system_overview(
    runner: CommandRunner,
    _args: dict[str, str],
) -> ToolEnvelope:
    data: dict[str, Any] = {}
    sources: list[str] = []
    notes: list[str] = []
    unknown_reasons: list[str] = []

    os_rel = runner.read_file("/etc/os-release")
    if os_rel.status == "ok":
        parsed_os = parse_os_release(os_rel.content)
        data["os"] = parsed_os
        sources.append("/etc/os-release")
    else:
        notes.append("/etc/os-release could not be read.")

    uname_res = runner.run_command("uname_info")
    if uname_res.status == "ok":
        parsed_uname = parse_uname(uname_res.stdout)
        data["kernel"] = parsed_uname.get("kernel_release")
        data["kernel_name"] = parsed_uname.get("kernel_name")
        data["architecture"] = parsed_uname.get("architecture")
        sources.append("uname -s -r -m")
    else:
        proc_ver = runner.read_file("/proc/version")
        if proc_ver.status == "ok" and proc_ver.content.strip():
            data["kernel"] = proc_ver.content.strip().split()[2] if len(proc_ver.content.split()) >= 3 else proc_ver.content.strip()
            sources.append("/proc/version")

    virt_res = runner.run_command("systemd_detect_virt")
    if virt_res.status == "ok":
        virt_val = virt_res.stdout.strip()
        data["virtualization"] = virt_val if virt_val and virt_val != "none" else "none"
        data["is_vm"] = data["virtualization"] != "none"
        sources.append("systemd-detect-virt")
    elif virt_res.returncode == 1 and virt_res.stdout.strip() == "none":
        # systemd-detect-virt exits 1 with stdout "none" on bare metal!
        data["virtualization"] = "none"
        data["is_vm"] = False
        sources.append("systemd-detect-virt")
    elif virt_res.status == "missing_tool":
        data["virtualization"] = None
        notes.append("systemd-detect-virt not installed; virtualization status not detected.")

    raw_dmi: dict[str, str] = {}
    for fname in sorted(ALLOWED_DMI_FILES):
        fpath = f"/sys/class/dmi/id/{fname}"
        fres = runner.read_file(fpath)
        if fres.status == "ok" and fres.content.strip():
            raw_dmi[fname] = fres.content
    if raw_dmi:
        data["dmi"] = parse_dmi_fields(raw_dmi)
        sources.append("/sys/class/dmi/id/*")
    else:
        data["dmi"] = {}
        notes.append("DMI vendor/BIOS metadata unavailable (common in VMs or ARM boards).")

    if not sources:
        unknown_reasons.append("not_collectable")
        return ToolEnvelope(
            tool="get_system_overview",
            status="error",
            data=data,
            notes=notes,
            sources=sources,
            confidence="low",
            unknown_reasons=["not_collectable"],
        )

    status = "ok" if data.get("os") and data.get("kernel") else "partial"
    return ToolEnvelope(
        tool="get_system_overview",
        status=status,
        data=data,
        notes=notes,
        sources=sources,
        confidence="high" if status == "ok" else "medium",
    )


TOOL_DEFINITION = ToolDefinition(
    name="get_system_overview",
    description=(
        "Get Linux distro, kernel version, CPU architecture, virtualization status, "
        "and system vendor/model/BIOS overview."
    ),
    handler=run_get_system_overview,
    cache_class="static",
)
