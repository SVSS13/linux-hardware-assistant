"""Parser for /etc/os-release and uname output."""

from __future__ import annotations

from typing import Any


def parse_os_release(text: str) -> dict[str, Any]:
    """Parse KEY=VALUE lines from /etc/os-release."""
    result: dict[str, str] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, val = stripped.partition("=")
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
            val = val[1:-1]
        result[key] = val

    return {
        "name": result.get("NAME"),
        "pretty_name": result.get("PRETTY_NAME") or result.get("NAME"),
        "id": result.get("ID"),
        "version_id": result.get("VERSION_ID"),
        "version": result.get("VERSION"),
    }


def parse_uname(text: str) -> dict[str, str | None]:
    """Parse `uname -s -r -m` output."""
    parts = text.strip().split()
    if len(parts) < 3:
        return {"kernel_name": None, "kernel_release": None, "architecture": None}
    return {
        "kernel_name": parts[0],
        "kernel_release": parts[1],
        "architecture": parts[2],
    }
