"""Parsers for `lspci -mm` and `lsusb` (device names only)."""

from __future__ import annotations

import re
import shlex
from typing import Any

LSUSB_RE = re.compile(
    r"^Bus\s+(\d+)\s+Device\s+(\d+):\s+ID\s+([0-9a-fA-F]{4}:[0-9a-fA-F]{4})\s*(.*)$"
)


def parse_lspci_mm(text: str) -> list[dict[str, Any]]:
    """Parse `lspci -mm` into slot, class, vendor, and device names."""
    devices: list[dict[str, Any]] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        try:
            tokens = shlex.split(stripped)
        except ValueError:
            continue
        if len(tokens) < 4:
            continue
        devices.append(
            {
                "slot": tokens[0],
                "class": tokens[1],
                "vendor": tokens[2],
                "device": tokens[3],
            }
        )
    return devices


def parse_lsusb(text: str) -> list[dict[str, Any]]:
    """Parse `lsusb` output into bus, device, usb_id, and name."""
    devices: list[dict[str, Any]] = []
    for line in text.splitlines():
        m = LSUSB_RE.match(line.strip())
        if not m:
            continue
        name = m.group(4).strip() or "Unknown USB Device"
        devices.append(
            {
                "bus": m.group(1),
                "device": m.group(2),
                "usb_id": m.group(3).lower(),
                "name": name,
            }
        )
    return devices
