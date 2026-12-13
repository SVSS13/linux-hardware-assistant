"""Parsers for lscpu -J and /proc/cpuinfo."""

from __future__ import annotations

import json
import re
from typing import Any

TRACKED_FLAGS = ("vmx", "svm", "avx2", "avx512f", "aes", "neon", "asimd")

# Localized or variant lscpu field name aliases mapped to canonical keys.
LSCPU_KEY_MAP: dict[str, str] = {
    "architecture": "architecture",
    "architektur": "architecture",
    "model name": "model_name",
    "modellname": "model_name",
    "nom de modèle": "model_name",
    "vendor id": "vendor_id",
    "anbieterkennung": "vendor_id",
    "cpu(s)": "logical_cpus",
    "thread(s) per core": "threads_per_core",
    "thread(s) pro kern": "threads_per_core",
    "core(s) per socket": "cores_per_socket",
    "kern(e) pro sockel": "cores_per_socket",
    "socket(s)": "sockets",
    "sockel": "sockets",
    "cpu max mhz": "max_mhz",
    "maximale taktfrequenz der cpu": "max_mhz",
    "cpu min mhz": "min_mhz",
    "minimale taktfrequenz der cpu": "min_mhz",
    "cpu mhz": "current_mhz",
    "l1d cache": "l1d_cache",
    "l1d": "l1d_cache",
    "l1i cache": "l1i_cache",
    "l1i": "l1i_cache",
    "l2 cache": "l2_cache",
    "l2": "l2_cache",
    "l3 cache": "l3_cache",
    "l3": "l3_cache",
    "flags": "flags",
    "markierungen": "flags",
    "virtualization": "virtualization",
    "virtualisierung": "virtualization",
}


def _parse_locale_float(raw: str | None) -> float | None:
    if not raw:
        return None
    cleaned = raw.strip()
    # Handle European decimal commas like "4200,0000" when no dot is present.
    if "," in cleaned and "." not in cleaned:
        cleaned = cleaned.replace(",", ".")
    elif "," in cleaned and "." in cleaned:
        cleaned = cleaned.replace(",", "")
    match = re.search(r"-?\d+(?:\.\d+)?", cleaned)
    if not match:
        return None
    try:
        return round(float(match.group(0)), 2)
    except ValueError:
        return None


def _parse_int(raw: str | None) -> int | None:
    val = _parse_locale_float(raw)
    return int(val) if val is not None else None


def _extract_flags(flags_str: str | None) -> dict[str, bool]:
    tokens = set((flags_str or "").lower().split())
    return {
        "virtualization": bool({"vmx", "svm"} & tokens),
        "avx2": "avx2" in tokens,
        "avx512": any(t.startswith("avx512") for t in tokens),
        "aes": "aes" in tokens,
        "neon": bool({"neon", "asimd"} & tokens),
    }


def parse_lscpu_json(text: str) -> dict[str, Any]:
    """Parse `lscpu -J` JSON output (handles nested children and locale variations)."""
    if not text.strip():
        return {}
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return {}

    entries = payload.get("lscpu")
    if not isinstance(entries, list):
        return {}

    flat: dict[str, str] = {}

    def _walk(items: list[Any]) -> None:
        for item in items:
            if not isinstance(item, dict):
                continue
            field = str(item.get("field", "")).strip().rstrip(":").lower()
            data = item.get("data")
            if field and data is not None:
                canonical = LSCPU_KEY_MAP.get(field)
                if canonical and canonical not in flat:
                    flat[canonical] = str(data).strip()
            children = item.get("children")
            if isinstance(children, list):
                _walk(children)

    _walk(entries)
    if not flat:
        return {}

    sockets = _parse_int(flat.get("sockets")) or 1
    cores_per_socket = _parse_int(flat.get("cores_per_socket"))
    threads_per_core = _parse_int(flat.get("threads_per_core"))
    logical_cpus = _parse_int(flat.get("logical_cpus"))
    physical_cores = (
        sockets * cores_per_socket
        if cores_per_socket is not None
        else (
            logical_cpus // threads_per_core
            if logical_cpus and threads_per_core
            else None
        )
    )

    flags = _extract_flags(flat.get("flags"))
    if flat.get("virtualization"):
        flags["virtualization"] = True

    caches = {
        k: flat[v]
        for k, v in (
            ("l1d", "l1d_cache"),
            ("l1i", "l1i_cache"),
            ("l2", "l2_cache"),
            ("l3", "l3_cache"),
        )
        if v in flat
    }

    return {
        "model_name": flat.get("model_name"),
        "vendor_id": flat.get("vendor_id"),
        "architecture": flat.get("architecture"),
        "sockets": sockets,
        "physical_cores": physical_cores,
        "logical_threads": logical_cpus,
        "threads_per_core": threads_per_core,
        "min_mhz": _parse_locale_float(flat.get("min_mhz")),
        "max_mhz": _parse_locale_float(flat.get("max_mhz")),
        "current_mhz": _parse_locale_float(flat.get("current_mhz")),
        "caches": caches,
        "features": flags,
    }


def parse_proc_cpuinfo(text: str) -> dict[str, Any]:
    """Parse /proc/cpuinfo as a fallback when lscpu is missing or unparseable."""
    if not text.strip():
        return {}

    blocks = [b for b in re.split(r"\n\s*\n", text.strip()) if b.strip()]
    processors: list[dict[str, str]] = []
    global_meta: dict[str, str] = {}

    for block in blocks:
        entry: dict[str, str] = {}
        for line in block.splitlines():
            if ":" not in line:
                continue
            key, _, val = line.partition(":")
            entry[key.strip().lower()] = val.strip()
        if "processor" in entry:
            processors.append(entry)
        else:
            global_meta.update(entry)

    if not processors:
        return {}

    first = processors[0]
    model_name = (
        first.get("model name")
        or global_meta.get("model")
        or global_meta.get("hardware")
        or first.get("cpu part")
    )
    vendor_id = first.get("vendor_id") or first.get("cpu implementer")

    physical_ids = {p["physical id"] for p in processors if "physical id" in p}
    core_pairs = {
        (p.get("physical id", "0"), p["core id"])
        for p in processors
        if "core id" in p
    }
    sockets = len(physical_ids) if physical_ids else 1
    logical_threads = len(processors)
    if core_pairs:
        physical_cores: int | None = len(core_pairs)
    elif first.get("cpu cores") and first["cpu cores"].isdigit():
        physical_cores = int(first["cpu cores"]) * sockets
    else:
        physical_cores = logical_threads

    mhz_vals = [
        v
        for p in processors
        if (v := _parse_locale_float(p.get("cpu mhz"))) is not None
    ]
    flags_str = first.get("flags") or first.get("features") or ""

    return {
        "model_name": model_name,
        "vendor_id": vendor_id,
        "architecture": None,
        "sockets": sockets,
        "physical_cores": physical_cores,
        "logical_threads": logical_threads,
        "threads_per_core": (
            logical_threads // physical_cores if physical_cores else None
        ),
        "min_mhz": min(mhz_vals) if mhz_vals else None,
        "max_mhz": max(mhz_vals) if mhz_vals else None,
        "current_mhz": mhz_vals[0] if mhz_vals else None,
        "caches": {"cache_size": first["cache size"]} if "cache size" in first else {},
        "features": _extract_flags(flags_str),
    }
