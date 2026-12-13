"""Tool: get_pci_usb_devices (`lspci -mm` and `lsusb`, names only)."""

from __future__ import annotations

from typing import Any

from hwassistant.parsers.devices import parse_lspci_mm, parse_lsusb
from hwassistant.safety.runner import CommandRunner
from hwassistant.tools.base import ToolDefinition, ToolEnvelope, UnknownReason


def run_get_pci_usb_devices(
    runner: CommandRunner,
    args: dict[str, str],
) -> ToolEnvelope:
    bus = args.get("bus", "all")
    data: dict[str, Any] = {}
    sources: list[str] = []
    notes: list[str] = []
    unknown_reasons: list[UnknownReason] = []

    if bus in ("all", "pci"):
        pci_res = runner.run_command("lspci_mm")
        if pci_res.status == "ok":
            pci_devs = parse_lspci_mm(pci_res.stdout)
            data["pci_devices"] = pci_devs
            data["pci_count"] = len(pci_devs)
            sources.append("lspci -mm")
        elif pci_res.status == "missing_tool":
            data["pci_devices"] = []
            data["pci_count"] = 0
            notes.append("`lspci` is not installed.")
            unknown_reasons.append("tool_missing")
        else:
            data["pci_devices"] = []
            data["pci_count"] = 0
            notes.append(f"lspci failed ({pci_res.status}).")

    if bus in ("all", "usb"):
        usb_res = runner.run_command("lsusb")
        if usb_res.status == "ok":
            usb_devs = parse_lsusb(usb_res.stdout)
            data["usb_devices"] = usb_devs
            data["usb_count"] = len(usb_devs)
            sources.append("lsusb")
        elif usb_res.status == "missing_tool":
            data["usb_devices"] = []
            data["usb_count"] = 0
            notes.append("`lsusb` is not installed.")
            if "tool_missing" not in unknown_reasons:
                unknown_reasons.append("tool_missing")
        else:
            data["usb_devices"] = []
            data["usb_count"] = 0
            notes.append(f"lsusb failed ({usb_res.status}).")

    if not sources:
        return ToolEnvelope(
            tool="get_pci_usb_devices",
            status="missing_tool" if "tool_missing" in unknown_reasons else "error",
            data=data,
            notes=notes,
            sources=[],
            confidence="low",
            unknown_reasons=unknown_reasons or ["not_collectable"],
        )

    status = "partial" if unknown_reasons else "ok"
    return ToolEnvelope(
        tool="get_pci_usb_devices",
        status=status,
        data=data,
        notes=notes,
        sources=sources,
        confidence="high" if status == "ok" else "medium",
        unknown_reasons=unknown_reasons,
    )


TOOL_DEFINITION = ToolDefinition(
    name="get_pci_usb_devices",
    description="List PCI and/or USB hardware devices by vendor and device name.",
    handler=run_get_pci_usb_devices,
    enum_args={"bus": ("all", "pci", "usb")},
    arg_descriptions={"bus": "Filter by bus type: all, pci, or usb."},
    cache_class="static",
)
