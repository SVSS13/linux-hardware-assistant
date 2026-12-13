"""Parsers for `lspci -mm -nn`, `nvidia-smi`, and /sys/class/drm."""

from __future__ import annotations

import csv
import io
import re
import shlex
from typing import Any

GPU_CLASS_KEYWORDS = ("vga", "3d", "display")
PCI_ID_RE = re.compile(r"\s*\[([0-9a-fA-F]{4})\]\s*$")
VRAM_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(MiB|GiB|MB|GB)", re.IGNORECASE)


def _strip_pci_id(text: str) -> tuple[str, str | None]:
    match = PCI_ID_RE.search(text)
    if match:
        return text[: match.start()].strip(), match.group(1).lower()
    return text.strip(), None


def parse_lspci_gpus(text: str) -> list[dict[str, Any]]:
    """Parse `lspci -mm -nn` lines and filter to VGA / 3D / Display controllers."""
    gpus: list[dict[str, Any]] = []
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
        slot, dev_class, vendor, device = tokens[0], tokens[1], tokens[2], tokens[3]
        if not any(kw in dev_class.lower() for kw in GPU_CLASS_KEYWORDS):
            continue
        class_clean, class_id = _strip_pci_id(dev_class)
        vendor_clean, vendor_id = _strip_pci_id(vendor)
        device_clean, device_id = _strip_pci_id(device)

        is_integrated = any(
            k in vendor_clean.lower() for k in ("intel",)
        ) or ("integrated" in device_clean.lower())
        gpus.append(
            {
                "slot": slot,
                "device_class": class_clean,
                "class_id": class_id,
                "vendor": vendor_clean,
                "vendor_id": vendor_id,
                "model": device_clean,
                "device_id": device_id,
                "kind": "iGPU" if is_integrated else "dGPU",
                "vram_mib": None,
                "vram_gib": None,
                "driver_version": None,
            }
        )
    return gpus


def parse_nvidia_smi_csv(text: str) -> list[dict[str, Any]]:
    """Parse `nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv`."""
    if not text.strip():
        return []
    reader = csv.reader(io.StringIO(text.strip()))
    rows = [r for r in reader if r]
    if not rows:
        return []

    # Skip header if present.
    start_idx = 1 if any("name" in c.lower() for c in rows[0]) else 0
    results: list[dict[str, Any]] = []
    for row in rows[start_idx:]:
        if len(row) < 2:
            continue
        name = row[0].strip()
        mem_raw = row[1].strip() if len(row) > 1 else ""
        driver = row[2].strip() if len(row) > 2 else None

        vram_mib: int | None = None
        m = VRAM_RE.search(mem_raw)
        if m:
            val = float(m.group(1))
            unit = m.group(2).lower()
            if unit in ("gib", "gb"):
                vram_mib = int(round(val * 1024))
            else:
                vram_mib = int(round(val))

        results.append(
            {
                "name": name,
                "vram_mib": vram_mib,
                "vram_gib": round(vram_mib / 1024.0, 2) if vram_mib is not None else None,
                "driver_version": driver or None,
            }
        )
    return results


def parse_drm_uevent(text: str) -> dict[str, str]:
    """Parse key=value pairs from /sys/class/drm/card*/device/uevent."""
    data: dict[str, str] = {}
    for line in text.splitlines():
        if "=" in line:
            k, _, v = line.partition("=")
            data[k.strip()] = v.strip()
    return data
