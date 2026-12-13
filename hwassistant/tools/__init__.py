"""Default tool registry containing all 10 hardware inspection tools."""

from __future__ import annotations

from hwassistant.safety.allowlist import BlockedAttemptLog
from hwassistant.tools import (
    battery,
    board,
    cpu,
    gpu,
    memory,
    network,
    pci_usb,
    sensors,
    storage,
    system_overview,
)
from hwassistant.tools.base import ToolDefinition, ToolEnvelope, ToolRegistry

ALL_TOOLS: tuple[ToolDefinition, ...] = (
    system_overview.TOOL_DEFINITION,
    cpu.TOOL_DEFINITION,
    memory.TOOL_DEFINITION,
    storage.TOOL_DEFINITION,
    gpu.TOOL_DEFINITION,
    battery.TOOL_DEFINITION,
    network.TOOL_DEFINITION,
    board.TOOL_DEFINITION,
    pci_usb.TOOL_DEFINITION,
    sensors.TOOL_DEFINITION,
)


def build_default_registry(
    blocked_log: BlockedAttemptLog | None = None,
) -> ToolRegistry:
    """Create a ToolRegistry with all 10 typed hardware tools."""
    return ToolRegistry(list(ALL_TOOLS), blocked_log=blocked_log)


__all__ = ["ALL_TOOLS", "ToolDefinition", "ToolEnvelope", "ToolRegistry", "build_default_registry"]
