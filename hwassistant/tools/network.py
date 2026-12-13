"""Tool: get_network (`ip -j link` + /sys/class/net/*; MACs redacted at parse time)."""

from __future__ import annotations

import os
from typing import Any

from hwassistant.parsers.network import parse_ip_link_json
from hwassistant.safety.runner import CommandRunner
from hwassistant.tools.base import ToolDefinition, ToolEnvelope


def run_get_network(
    runner: CommandRunner,
    _args: dict[str, str],
) -> ToolEnvelope:
    sources: list[str] = []
    notes: list[str] = ["MAC addresses are redacted at parse time for privacy."]

    wireless_paths = runner.glob_files("/sys/class/net/*/wireless")
    wireless_ifaces = {
        os.path.basename(os.path.dirname(p.rstrip("/"))) for p in wireless_paths
    }

    net_dirs = runner.glob_files("/sys/class/net/*")
    iface_names = sorted(
        {os.path.basename(p.rstrip("/")) for p in net_dirs if os.path.basename(p.rstrip("/"))}
    )
    speeds_mbps: dict[str, int | None] = {}
    sys_used = False
    for name in iface_names:
        speed_res = runner.read_file(f"/sys/class/net/{name}/speed")
        if speed_res.status == "ok":
            sys_used = True
            try:
                spd = int(speed_res.content.strip())
                speeds_mbps[name] = spd if spd > 0 else None
            except ValueError:
                speeds_mbps[name] = None
    if sys_used or wireless_paths:
        sources.append("/sys/class/net/*")

    ip_res = runner.run_command("ip_link_json")
    interfaces: list[dict[str, Any]] = []
    if ip_res.status == "ok":
        interfaces = parse_ip_link_json(
            ip_res.stdout,
            wireless_ifaces=wireless_ifaces,
            speeds_mbps=speeds_mbps,
        )
        sources.append("ip -j link")
    elif iface_names:
        # Fallback to /sys/class/net/* when `ip` binary is missing.
        notes.append("`ip` command unavailable; fell back to /sys/class/net/*.")
        for name in iface_names:
            oper = runner.read_file(f"/sys/class/net/{name}/operstate")
            kind = (
                "loopback"
                if name == "lo"
                else ("wireless" if name in wireless_ifaces else "wired")
            )
            interfaces.append(
                {
                    "name": name,
                    "kind": kind,
                    "link_type": None,
                    "operstate": oper.content.strip() if oper.status == "ok" else None,
                    "mtu": None,
                    "speed_mbps": speeds_mbps.get(name),
                    "mac_redacted": True,
                }
            )
    else:
        return ToolEnvelope(
            tool="get_network",
            status="missing_tool" if ip_res.status == "missing_tool" else "error",
            data={"interface_count": 0, "interfaces": []},
            notes=notes + ["Could not inspect network interfaces."],
            sources=sources,
            confidence="low",
            unknown_reasons=["tool_missing"] if ip_res.status == "missing_tool" else ["not_collectable"],
        )

    physical = [i for i in interfaces if i["kind"] in ("wired", "wireless")]
    return ToolEnvelope(
        tool="get_network",
        status="ok",
        data={
            "interface_count": len(interfaces),
            "has_wifi": any(i["kind"] == "wireless" for i in interfaces),
            "has_wired": any(i["kind"] == "wired" for i in interfaces),
            "physical_interfaces": physical,
            "interfaces": interfaces,
        },
        notes=notes,
        sources=sources,
        confidence="high",
    )


TOOL_DEFINITION = ToolDefinition(
    name="get_network",
    description=(
        "List network interfaces (wired Ethernet, wireless Wi-Fi, virtual), "
        "link state, and link speed in Mbps (MAC addresses redacted)."
    ),
    handler=run_get_network,
    cache_class="static",
)
