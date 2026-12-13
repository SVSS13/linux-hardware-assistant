"""Parser for `lsblk -J -b` output and /sys/block/*/queue/rotational."""

from __future__ import annotations

import json
from typing import Any


def _to_bool_rota(val: Any) -> bool | None:
    if isinstance(val, bool):
        return val
    if isinstance(val, int):
        return val != 0
    if isinstance(val, str):
        s = val.strip().lower()
        if s in ("1", "true", "yes"):
            return True
        if s in ("0", "false", "no"):
            return False
    return None


def _classify_media(name: str, tran: str | None, rotational: bool | None) -> str:
    lname = name.lower()
    ltran = (tran or "").lower()
    if ltran == "nvme" or lname.startswith("nvme"):
        return "NVMe SSD"
    if lname.startswith("mmcblk") or ltran in ("mmc", "sd"):
        return "eMMC/SD"
    if ltran == "usb":
        return "USB"
    if lname.startswith(("vd", "xvd")):
        return "Virtual Disk"
    if rotational is True:
        return "HDD"
    if rotational is False:
        if ltran in ("sata", "ata", "sas"):
            return "SATA SSD"
        return "SSD"
    return "Unknown"


def _collect_mountpoints(dev: dict[str, Any]) -> list[str]:
    mounts: list[str] = []
    raw_mps = dev.get("mountpoints")
    if isinstance(raw_mps, list):
        for mp in raw_mps:
            if isinstance(mp, str) and mp:
                mounts.append(mp)
    elif isinstance(dev.get("mountpoint"), str) and dev["mountpoint"]:
        mounts.append(dev["mountpoint"])
    for child in dev.get("children") or []:
        if isinstance(child, dict):
            mounts.extend(_collect_mountpoints(child))
    return sorted(set(mounts))


def parse_lsblk_json(
    text: str,
    rotational_overrides: dict[str, bool] | None = None,
) -> dict[str, Any]:
    """Parse `lsblk -J -b` into normalized physical/virtual disk records."""
    if not text.strip():
        return {}
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return {}

    devices = payload.get("blockdevices")
    if not isinstance(devices, list):
        return {}

    overrides = rotational_overrides or {}
    disks: list[dict[str, Any]] = []

    for dev in devices:
        if not isinstance(dev, dict):
            continue
        dev_type = str(dev.get("type", "")).lower()
        if dev_type not in ("disk", ""):
            continue
        name = str(dev.get("name", "")).strip()
        if not name or name.startswith(("loop", "ram", "zram")):
            continue

        size_bytes_raw = dev.get("size")
        try:
            size_bytes = int(size_bytes_raw) if size_bytes_raw is not None else None
        except (ValueError, TypeError):
            size_bytes = None

        tran = dev.get("tran")
        tran_str = str(tran).strip().lower() if isinstance(tran, str) and tran.strip() else None

        rota = overrides.get(name)
        if rota is None:
            rota = _to_bool_rota(dev.get("rota"))

        media_type = _classify_media(name, tran_str, rota)
        model_raw = dev.get("model")
        model = str(model_raw).strip() if isinstance(model_raw, str) and model_raw.strip() else None

        disks.append(
            {
                "name": name,
                "model": model,
                "size_bytes": size_bytes,
                "size_gb": round(size_bytes / 1e9, 1) if size_bytes is not None else None,
                "size_gib": round(size_bytes / (1024**3), 1) if size_bytes is not None else None,
                "transport": tran_str,
                "rotational": rota,
                "media_type": media_type,
                "is_nvme": media_type == "NVMe SSD",
                "mountpoints": _collect_mountpoints(dev),
            }
        )

    return {
        "disk_count": len(disks),
        "has_nvme": any(d["is_nvme"] for d in disks),
        "disks": disks,
    }
