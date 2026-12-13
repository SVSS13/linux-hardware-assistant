"""Parser for `ip -j link` and /sys/class/net/* metadata.

CRITICAL PRIVACY RULE: MAC addresses (`address`, `broadcast`, `permaddr`) are
redacted/dropped at parse time and never enter returned structures.
"""

from __future__ import annotations

import json
from typing import Any

MAC_KEYS = frozenset({"address", "broadcast", "permaddr"})


def _classify_interface(name: str, link_type: str | None, is_wireless: bool) -> str:
    lname = name.lower()
    if lname == "lo" or (link_type or "").lower() == "loopback":
        return "loopback"
    if is_wireless or lname.startswith(("wl", "wlan", "wlp")):
        return "wireless"
    if lname.startswith(("docker", "br-", "virbr", "veth", "tun", "tap", "wg", "tailscale")):
        return "virtual"
    if lname.startswith(("en", "eth", "em", "p")):
        return "wired"
    return "other"


def parse_ip_link_json(
    text: str,
    *,
    wireless_ifaces: set[str] | None = None,
    speeds_mbps: dict[str, int | None] | None = None,
) -> list[dict[str, Any]]:
    """Parse `ip -j link` JSON while dropping all MAC address fields at parse time."""
    if not text.strip():
        return []
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return []
    if not isinstance(payload, list):
        return []

    wireless_set = wireless_ifaces or set()
    speed_map = speeds_mbps or {}
    interfaces: list[dict[str, Any]] = []

    for entry in payload:
        if not isinstance(entry, dict):
            continue
        # Explicitly drop MAC keys before accessing any fields.
        sanitized = {k: v for k, v in entry.items() if k.lower() not in MAC_KEYS}
        name = str(sanitized.get("ifname", "")).strip()
        if not name:
            continue
        link_type = str(sanitized.get("link_type", "")).strip() or None
        operstate = str(sanitized.get("operstate", "")).strip() or None
        mtu = sanitized.get("mtu") if isinstance(sanitized.get("mtu"), int) else None
        is_wireless = name in wireless_set
        kind = _classify_interface(name, link_type, is_wireless)
        speed = speed_map.get(name)

        interfaces.append(
            {
                "name": name,
                "kind": kind,
                "link_type": link_type,
                "operstate": operstate,
                "mtu": mtu,
                "speed_mbps": speed if (isinstance(speed, int) and speed > 0) else None,
                "mac_redacted": True,
            }
        )
    return interfaces
