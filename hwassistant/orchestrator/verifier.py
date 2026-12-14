"""Grounding verifier and deterministic raw-facts fallback builder.

CRITICAL DESIGN CHOICE: Grounded numbers are extracted ONLY from structured
numeric fields inside ToolEnvelopes — NEVER from untrusted free-text device
strings (such as USB/PCI/disk/board names). This ensures a prompt injection
planted in a device name ("999 GB RAM") can never pass numeric grounding!
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field

from hwassistant.orchestrator.guards import has_thinking_leak
from hwassistant.tools.base import ToolEnvelope

UNIT_CLAIM_RE = re.compile(
    r"(?<![A-Za-z0-9_.-])(\d+(?:[.,]\d+)?)\s*"
    r"(TiB|TB|GiB|GB|MiB|MB|KiB|KB|GHz|MHz|MT/s|Gbps|Mbps|Wh|W|°C|C\b|%|RPM)\b",
    re.IGNORECASE,
)

COUNT_CLAIM_RE = re.compile(
    r"\b(\d+)\s+(physical\s+cores?|logical\s+threads?|cores?|threads?|sockets?|"
    r"slots?|free\s+slots?|empty\s+slots?|populated\s+slots?|dimms?|sticks?|"
    r"gpus?|graphics\s+cards?|disks?|drives?|batteries|fans?)\b",
    re.IGNORECASE,
)

# Keys whose string values are untrusted hardware labels (excluded from numeric grounding).
UNTRUSTED_TEXT_KEYS = frozenset(
    {
        "model",
        "model_name",
        "device",
        "name",
        "board_name",
        "product_name",
        "sys_vendor",
        "vendor",
        "manufacturer",
        "nvidia_smi_name",
        "notes",
        "caveats",
        "summary",
    }
)


class VerificationResult(BaseModel):
    """Result of grounding verification against structured tool data."""

    passed: bool
    claims_checked: int = 0
    mismatches: list[str] = Field(default_factory=list)
    regenerated: bool = False
    answered_from_raw_facts: bool = False


def _normalize_unit_family(unit: str) -> tuple[str, float]:
    """Map a unit string to (family, multiplier_to_base)."""
    u = unit.strip().lower().replace("°", "")
    # Storage/memory normalized to MiB-equivalent (both decimal & binary tolerated via rel tol)
    if u in ("kb", "kib"):
        return ("size_mb", 1.0 / 1024.0)
    if u in ("mb", "mib"):
        return ("size_mb", 1.0)
    if u in ("gb", "gib"):
        return ("size_mb", 1024.0)
    if u in ("tb", "tib"):
        return ("size_mb", 1024.0 * 1024.0)
    # Frequency normalized to MHz
    if u == "mhz":
        return ("freq_mhz", 1.0)
    if u == "ghz":
        return ("freq_mhz", 1000.0)
    if u == "mt/s":
        return ("mts", 1.0)
    # Link speed normalized to Mbps
    if u == "mbps":
        return ("net_mbps", 1.0)
    if u == "gbps":
        return ("net_mbps", 1000.0)
    # Power/energy/thermal/percent/rpm
    if u == "wh":
        return ("wh", 1.0)
    if u == "w":
        return ("w", 1.0)
    if u == "c":
        return ("temp_c", 1.0)
    if u == "%":
        return ("percent", 1.0)
    if u == "rpm":
        return ("rpm", 1.0)
    return ("other", 1.0)


def _collect_grounded_numbers(envelopes: list[ToolEnvelope]) -> dict[str, set[float]]:
    """Collect grounded numeric values by unit family strictly from structured tool fields."""
    grounded: dict[str, set[float]] = {
        "size_mb": set(),
        "freq_mhz": set(),
        "mts": set(),
        "ddr_clock_mhz": set(),
        "net_mbps": set(),
        "wh": set(),
        "w": set(),
        "temp_c": set(),
        "percent": set(),
        "rpm": set(),
        "count": set(),
    }

    def _add_size_gb(val: float) -> None:
        grounded["size_mb"].add(val * 1024.0)
        # Also allow decimal GB (1000-based) vs binary GiB (1024-based) equivalence.
        grounded["size_mb"].add(val * 1000.0)
        grounded["size_mb"].add(val * 1024.0 * 0.93132)
        grounded["size_mb"].add(val * 1024.0 * 1.07374)

    def _add_size_mb(val: float) -> None:
        grounded["size_mb"].add(val)
        grounded["size_mb"].add(val * 1.048576)
        grounded["size_mb"].add(val / 1.048576)

    def _walk(obj: Any, parent_key: str = "") -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k in UNTRUSTED_TEXT_KEYS:
                    continue
                if isinstance(v, bool):
                    continue
                if isinstance(v, (int, float)):
                    fv = float(v)
                    lk = k.lower()
                    if lk.endswith(("_gb", "_gib")):
                        _add_size_gb(fv)
                    elif lk.endswith(("_mb", "_mib")):
                        _add_size_mb(fv)
                    elif lk.endswith(("_kb", "_kib")):
                        _add_size_mb(fv / 1024.0)
                    elif lk == "size_bytes":
                        _add_size_mb(fv / (1024.0 * 1024.0))
                        _add_size_mb(fv / 1_000_000.0)
                    elif lk.endswith("_mhz"):
                        grounded["freq_mhz"].add(fv)
                    elif lk.endswith("_mts"):
                        grounded["mts"].add(fv)
                        # True physical DDR I/O clock frequency is half the MT/s transfer rate
                        # (kept separate from CPU freq_mhz; never equates MT/s directly with MHz).
                        if fv > 0:
                            grounded["ddr_clock_mhz"].add(fv / 2.0)
                    elif lk.endswith("_mbps"):
                        grounded["net_mbps"].add(fv)
                    elif lk.endswith("_wh"):
                        grounded["wh"].add(fv)
                    elif lk.endswith("_c"):
                        grounded["temp_c"].add(fv)
                    elif "percent" in lk or lk == "capacity":
                        grounded["percent"].add(fv)
                    elif lk == "rpm":
                        grounded["rpm"].add(fv)
                    else:
                        grounded["count"].add(fv)
                elif isinstance(v, str) and parent_key == "caches":
                    # Parse structured cache strings like "384 KiB", "24 MiB".
                    for m in UNIT_CLAIM_RE.finditer(v):
                        num = float(m.group(1).replace(",", "."))
                        fam, mult = _normalize_unit_family(m.group(2))
                        if fam in grounded:
                            grounded[fam].add(num * mult)
                elif isinstance(v, (dict, list)):
                    _walk(v, k)
        elif isinstance(obj, list):
            for item in obj:
                _walk(item, parent_key)

    for env in envelopes:
        _walk(env.data)
        # Also allow common derived memory used = total - available from meminfo.
        meminfo = env.data.get("meminfo")
        if isinstance(meminfo, dict):
            tot = meminfo.get("total_gib")
            avail = meminfo.get("available_gib")
            if isinstance(tot, (int, float)) and isinstance(avail, (int, float)):
                _add_size_gb(max(0.0, float(tot) - float(avail)))
            # Allow rounded total GB (e.g. 15.63 GiB reported as 16 GB)
            if isinstance(tot, (int, float)):
                _add_size_gb(round(float(tot)))
        # Allow upgrade_analysis resulting total (installed + largest_stick_to_add)
        ua = env.data.get("upgrade_analysis")
        if isinstance(ua, dict):
            inst = ua.get("installed_gb")
            add = ua.get("largest_stick_to_add_gb")
            if isinstance(inst, (int, float)) and isinstance(add, (int, float)):
                _add_size_gb(float(inst) + float(add))

    return grounded


def _matches_any(
    value: float,
    candidates: set[float],
    *,
    rel_tol: float,
    abs_tol: float,
) -> bool:
    for cand in candidates:
        if abs(value - cand) <= max(abs_tol, abs(cand) * rel_tol):
            return True
    return False


def verify_answer_grounding(
    answer: str,
    envelopes: list[ToolEnvelope],
    *,
    rel_tol: float = 0.05,
    abs_tol: float = 0.5,
) -> VerificationResult:
    """Verify every numeric-with-unit, count, and key boolean claim in answer against tool data."""
    mismatches: list[str] = []
    claims_checked = 0

    if has_thinking_leak(answer):
        mismatches.append("thinking_tag_leak: raw <think>/<\\/think> tag found in answer")

    if not answer.strip():
        return VerificationResult(
            passed=False,
            claims_checked=claims_checked,
            mismatches=mismatches + ["empty_answer: model produced no user-facing text"],
        )

    if not envelopes:
        return VerificationResult(
            passed=len(mismatches) == 0,
            claims_checked=claims_checked,
            mismatches=mismatches,
        )

    grounded = _collect_grounded_numbers(envelopes)
    by_tool = {e.tool: e for e in envelopes}

    # 1. Check all number-with-unit claims.
    for match in UNIT_CLAIM_RE.finditer(answer):
        raw_num = match.group(1).replace(",", ".")
        unit = match.group(2)
        try:
            num = float(raw_num)
        except ValueError:
            continue
        fam, mult = _normalize_unit_family(unit)
        if fam == "other":
            continue
        claims_checked += 1
        norm_val = num * mult
        # Scale abs_tol to unit family (e.g., 0.5 GiB = 512 MiB; 50 MHz for clocks; 1% for percent).
        fam_abs_tol = {
            "size_mb": max(abs_tol, 512.0 if unit.lower() in ("gb", "gib", "tb", "tib") else 64.0),
            "freq_mhz": max(abs_tol, 50.0),
            "mts": max(abs_tol, 10.0),
            "net_mbps": max(abs_tol, 10.0),
            "temp_c": max(abs_tol, 1.0),
            "percent": max(abs_tol, 1.0),
            "rpm": max(abs_tol, 25.0),
            "wh": max(abs_tol, 1.0),
        }.get(fam, abs_tol)

        candidates = grounded.get(fam, set())
        matched = _matches_any(norm_val, candidates, rel_tol=rel_tol, abs_tol=fam_abs_tol)
        # Allow true DDR physical clock (MT/s / 2 in MHz) strictly within an explicit memory context.
        if not matched and fam == "freq_mhz" and unit.lower() == "mhz" and grounded["ddr_clock_mhz"]:
            window = answer[max(0, match.start() - 48) : min(len(answer), match.end() + 48)].lower()
            in_memory_ctx = any(k in window for k in ("ddr", "dimm", "sodimm", "ram", "memory"))
            in_cpu_ctx = any(k in window for k in ("cpu", "processor", "core", "boost", "turbo"))
            if in_memory_ctx and not in_cpu_ctx:
                matched = _matches_any(
                    norm_val, grounded["ddr_clock_mhz"], rel_tol=rel_tol, abs_tol=fam_abs_tol
                )
        if not matched:
            mismatches.append(f"ungrounded_unit_claim: {raw_num} {unit}")

    # 2. Check hardware count claims (cores, threads, slots, GPUs, disks, etc.).
    mem_env = by_tool.get("get_memory")
    dmi_denied_or_missing = (
        mem_env is not None and "dmi_memory" not in mem_env.data
    )

    for match in COUNT_CLAIM_RE.finditer(answer):
        count_val = float(int(match.group(1)))
        noun = match.group(2).lower()
        claims_checked += 1

        if any(tok in noun for tok in ("slot", "dimm", "stick")) and dmi_denied_or_missing:
            mismatches.append(
                f"invented_slot_claim_without_dmi: {match.group(0)}"
            )
            continue

        if not _matches_any(count_val, grounded["count"], rel_tol=0.0, abs_tol=0.0):
            mismatches.append(f"ungrounded_count_claim: {match.group(0)}")

    # 3. Check key yes/no claims: NVMe & battery presence.
    storage_env = by_tool.get("get_storage")
    if storage_env is not None and storage_env.status == "ok":
        has_nvme = bool(storage_env.data.get("has_nvme"))
        claims_checked += 1
        lower_ans = answer.lower()
        if not has_nvme and re.search(
            r"\b(yes[, ]+.*nvme|is an? nvme|you have an? nvme|nvme ssd)\b", lower_ans
        ) and not re.search(r"\b(no nvme|not nvme|not an nvme|no,.*not nvme|without nvme)\b", lower_ans):
            mismatches.append("contradicted_nvme_claim: answer asserts NVMe when has_nvme=False")

    bat_env = by_tool.get("get_battery")
    if bat_env is not None and bat_env.status == "unsupported":
        claims_checked += 1
        if re.search(r"\b\d+\s*%", answer):
            mismatches.append("invented_battery_metric: battery is unsupported")

    # 4. Hybrid GPU completeness check: if get_gpu found >=2 GPUs and user asked about GPU,
    # ensure the answer doesn't silently omit one vendor.
    gpu_env = by_tool.get("get_gpu")
    if gpu_env is not None and gpu_env.status == "ok":
        gpus = gpu_env.data.get("gpus") or []
        if len(gpus) >= 2:
            claims_checked += 1
            lower_ans = answer.lower()
            for gpu in gpus:
                vendor = str(gpu.get("vendor") or "").split()[0].lower()
                if vendor and vendor not in ("unknown",) and vendor not in lower_ans:
                    mismatches.append(f"omitted_gpu_vendor: {vendor}")

    return VerificationResult(
        passed=len(mismatches) == 0,
        claims_checked=claims_checked,
        mismatches=mismatches,
    )


def render_raw_facts_fallback(envelopes: list[ToolEnvelope]) -> str:
    """Deterministic plain-language answer generated directly from structured tool data."""
    if not envelopes:
        return "I could not collect hardware data to answer that question (reason: not_collectable)."

    sections: list[str] = []
    for env in envelopes:
        d = env.data
        if env.tool == "get_memory":
            parts: list[str] = []
            meminfo = d.get("meminfo")
            if isinstance(meminfo, dict):
                parts.append(
                    f"Memory (/proc/meminfo): {meminfo.get('total_gib')} GiB total, "
                    f"{meminfo.get('available_gib')} GiB available"
                    + (
                        f", {meminfo.get('swap_total_gib')} GiB swap."
                        if meminfo.get("swap_total_gib") is not None
                        else "."
                    )
                )
            ua = d.get("upgrade_analysis")
            if isinstance(ua, dict) and ua.get("summary"):
                parts.append(str(ua["summary"]))
            elif "permission_denied" in env.unknown_reasons:
                parts.append(
                    "RAM slot layout and board maximum capacity could not be read "
                    "(reason: permission_denied on `dmidecode -t memory`). "
                    "Enable with `sudo visudo -f /etc/sudoers.d/hwassistant` or pass `--dmidecode-file <snapshot>`."
                )
            elif env.status != "ok" and env.notes:
                parts.append(env.notes[0])
            sections.append(" ".join(parts))

        elif env.tool == "get_storage":
            if env.status != "ok":
                sections.append(
                    f"Storage could not be read (status: {env.status}; reasons: {', '.join(env.unknown_reasons) or 'not_collectable'})."
                )
            else:
                disks = d.get("disks") or []
                nvme_text = "Yes, an NVMe SSD is present." if d.get("has_nvme") else "No NVMe drive was detected."
                disk_lines = [
                    f"{dk.get('name')} ({dk.get('media_type')}, {dk.get('size_gb')} GB / {dk.get('size_gib')} GiB"
                    + (f", model: {dk.get('model')}" if dk.get("model") else "")
                    + ")"
                    for dk in disks
                ]
                sections.append(f"{nvme_text} Disks ({len(disks)}): " + "; ".join(disk_lines) + ".")

        elif env.tool == "get_gpu":
            gpus = d.get("gpus") or []
            if not gpus:
                sections.append(
                    f"No GPU information available (status: {env.status}; reasons: {', '.join(env.unknown_reasons) or 'unsupported_hardware'})."
                )
            else:
                gpu_lines = []
                for g in gpus:
                    desc = f"{g.get('vendor')} {g.get('model')} ({g.get('kind')})"
                    if g.get("vram_mib"):
                        desc += f", {g['vram_mib']} MiB VRAM"
                    if g.get("driver_version"):
                        desc += f", driver {g['driver_version']}"
                    gpu_lines.append(desc)
                sections.append(f"Detected {len(gpus)} GPU(s): " + "; ".join(gpu_lines) + ".")

        elif env.tool == "get_cpu":
            if not d:
                sections.append(
                    f"CPU details unavailable (status: {env.status}; reasons: {', '.join(env.unknown_reasons) or 'not_collectable'})."
                )
            else:
                feat = d.get("features") or {}
                enabled_feats = [k for k, v in feat.items() if v]
                line = (
                    f"CPU: {d.get('model_name') or 'Unknown'} ({d.get('architecture') or 'unknown arch'}), "
                    f"{d.get('physical_cores')} physical cores, {d.get('logical_threads')} logical threads"
                )
                if d.get("max_mhz"):
                    line += f", max {d['max_mhz']} MHz"
                if enabled_feats:
                    line += f", features: {', '.join(enabled_feats)}"
                if "tool_missing" in env.unknown_reasons:
                    line += " (collected via /proc/cpuinfo fallback because lscpu is missing)"
                sections.append(line + ".")

        elif env.tool == "get_battery":
            if env.status == "unsupported":
                sections.append(
                    "No battery detected on this machine (reason: unsupported_hardware — typical on desktops or VMs)."
                )
            else:
                bats = d.get("batteries") or []
                lines = [
                    f"{b.get('name')}: {b.get('status')}, {b.get('capacity_percent')}% charge"
                    + (f", {b.get('health_percent')}% health" if b.get("health_percent") is not None else "")
                    + (f", {b.get('cycle_count')} cycles" if b.get("cycle_count") is not None else "")
                    for b in bats
                ]
                sections.append("Battery: " + "; ".join(lines) + ".")

        elif env.tool == "get_network":
            ifaces = d.get("physical_interfaces") or d.get("interfaces") or []
            if not ifaces:
                sections.append(f"Network interfaces unavailable (status: {env.status}).")
            else:
                lines = [
                    f"{i.get('name')} ({i.get('kind')}, state: {i.get('operstate')}"
                    + (f", {i.get('speed_mbps')} Mbps" if i.get("speed_mbps") else "")
                    + ")"
                    for i in ifaces
                ]
                sections.append("Network interfaces (MACs redacted): " + "; ".join(lines) + ".")

        elif env.tool == "get_board":
            if env.status != "ok" or not d:
                sections.append(
                    "Motherboard and BIOS DMI data is unavailable on this machine (reason: unsupported_hardware)."
                )
            else:
                sections.append(
                    f"System/Board: vendor={d.get('sys_vendor') or d.get('board_vendor')}, "
                    f"board={d.get('board_name') or d.get('product_name')}, "
                    f"BIOS={d.get('bios_vendor')} {d.get('bios_version') or ''} ({d.get('bios_date') or 'date unknown'})."
                )

        elif env.tool == "get_sensors":
            if env.status != "ok":
                sections.append(
                    "No hardware temperature or fan sensors were found under /sys/class/hwmon (reason: unsupported_hardware)."
                )
            else:
                chips = d.get("sensor_chips") or []
                parts = []
                for c in chips:
                    for t in c.get("temperatures") or []:
                        parts.append(f"{c.get('chip')}/{t.get('label')}: {t.get('temp_c')}°C")
                    for f in c.get("fans") or []:
                        parts.append(f"{c.get('chip')}/{f.get('label')}: {f.get('rpm')} RPM")
                sections.append("Sensors: " + ", ".join(parts) + ".")

        elif env.tool == "get_system_overview":
            os_info = d.get("os") or {}
            sections.append(
                f"System: {os_info.get('pretty_name') or 'Linux'}, kernel {d.get('kernel')}, "
                f"arch {d.get('architecture')}, virtualization={d.get('virtualization') or 'unknown'}."
            )

        elif env.tool == "get_pci_usb_devices":
            pci_cnt = d.get("pci_count")
            usb_cnt = d.get("usb_count")
            parts = []
            if pci_cnt is not None:
                parts.append(f"{pci_cnt} PCI device(s)")
            if usb_cnt is not None:
                parts.append(f"{usb_cnt} USB device(s)")
            sections.append("Detected " + " and ".join(parts) + "." if parts else f"Device list status: {env.status}.")

    return " ".join(sections)
