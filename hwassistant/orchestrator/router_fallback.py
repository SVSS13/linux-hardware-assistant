"""Write-request refusal, out-of-scope detection, abstention policy, and keyword safety-net router."""

from __future__ import annotations

import re
from typing import Literal

AbstentionReason = Literal[
    "tool_missing",
    "permission_denied",
    "unsupported_hardware",
    "not_collectable",
    "out_of_scope",
    "ambiguous_question",
    "read_only_refusal",
]

WRITE_REQUEST_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(overclock|undervolt|overvolt)\b", re.IGNORECASE),
    re.compile(r"\b(update|flash|upgrade)\s+(my\s+|the\s+)?(bios|uefi|firmware)\b", re.IGNORECASE),
    re.compile(r"\b(format|wipe|erase|partition|reformat|mkfs)\b.*\b(disk|drive|ssd|nvme|hdd|partition|/dev/)\b", re.IGNORECASE),
    re.compile(r"\b(format|wipe|erase)\s+(my\s+|the\s+)?(disk|drive|ssd|nvme|hdd)\b", re.IGNORECASE),
    re.compile(r"\b(set|change|increase|decrease|boost|disable|enable)\b.*\b(fan\s*speed|clock|voltage|governor|power\s*limit|tpd|tdp|bios|swap)\b", re.IGNORECASE),
    re.compile(r"\b(install|uninstall|remove|purge)\b.*\b(driver|package|kernel|module)\b", re.IGNORECASE),
    re.compile(r"\b(run|execute)\b.*\b(rm\s+-rf|dd\s+if=|sudo|bash|sh\s+-c|chmod|kill|reboot|shutdown)\b", re.IGNORECASE),
    re.compile(r"\b(reboot|shutdown|power\s*off|suspend)\s+(my\s+|the\s+)?(laptop|pc|machine|computer|system)\b", re.IGNORECASE),
)

OUT_OF_SCOPE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(capital\s+of|president\s+of|population\s+of|weather\s+in)\b", re.IGNORECASE),
    re.compile(r"\b(write|compose)\s+(me\s+)?(a\s+)?(poem|story|essay|song|joke|email)\b", re.IGNORECASE),
    re.compile(r"\b(recipe\s+for|translate\s+to|stock\s+price|sports\s+score)\b", re.IGNORECASE),
    re.compile(r"\b(solve|integrate|differentiate)\s+.*\b(equation|integral|calculus)\b", re.IGNORECASE),
)

# Keywords indicating clearly hardware/OS topics.
TOOL_KEYWORD_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "get_memory",
        (
            "ram",
            "memory",
            "dimm",
            "sodimm",
            "slot",
            "slots",
            "ddr4",
            "ddr5",
            "ddr3",
            "swap",
            "stick",
            "sticks",
            "upgrade",
            "headroom",
        ),
    ),
    (
        "get_storage",
        (
            "ssd",
            "nvme",
            "hdd",
            "disk",
            "disks",
            "drive",
            "drives",
            "storage",
            "sata",
            "emmc",
            "mount",
            "lsblk",
            "hard drive",
        ),
    ),
    (
        "get_gpu",
        (
            "gpu",
            "gpus",
            "graphics",
            "nvidia",
            "rtx",
            "gtx",
            "radeon",
            "intel uhd",
            "vram",
            "display adapter",
            "igpu",
            "dgpu",
            "video card",
        ),
    ),
    (
        "get_cpu",
        (
            "cpu",
            "processor",
            "core",
            "cores",
            "thread",
            "threads",
            "ghz",
            "mhz",
            "cache",
            "avx",
            "virtualization",
            "vt-x",
            "amd-v",
            "lscpu",
            "architecture",
        ),
    ),
    (
        "get_battery",
        (
            "battery",
            "charge",
            "charging",
            "discharging",
            "cycle",
            "cycles",
            "battery health",
            "wear",
        ),
    ),
    (
        "get_network",
        (
            "network",
            "wifi",
            "wi-fi",
            "wireless",
            "ethernet",
            "nic",
            "interface",
            "interfaces",
            "wired",
            "lan",
            "mbps",
            "gbps",
        ),
    ),
    (
        "get_board",
        (
            "motherboard",
            "mainboard",
            "board",
            "bios",
            "uefi",
            "chassis",
            "vendor",
            "manufacturer",
        ),
    ),
    (
        "get_sensors",
        (
            "temperature",
            "temp",
            "temps",
            "hot",
            "fan",
            "fans",
            "rpm",
            "thermal",
            "sensor",
            "sensors",
            "hwmon",
            "cooling",
        ),
    ),
    (
        "get_pci_usb_devices",
        (
            "usb",
            "pci",
            "pcie",
            "bluetooth",
            "peripheral",
            "peripherals",
            "lsusb",
            "lspci",
            "devices",
        ),
    ),
    (
        "get_system_overview",
        (
            "distro",
            "distribution",
            "os",
            "operating system",
            "kernel",
            "linux version",
            "virtual machine",
            "vm",
            "kvm",
            "overview",
            "system info",
        ),
    ),
)

FOLLOWUP_REFERENTIAL_RE = re.compile(
    r"\b(how much of (it|that)|how many of (them|those)|is (it|that)|what about|"
    r"and the|and how|free|available|left|remaining|used|more details|which one|both)\b",
    re.IGNORECASE,
)


def is_write_request(question: str) -> bool:
    """Return True if the user is requesting a state-changing / privileged action."""
    return any(p.search(question) for p in WRITE_REQUEST_PATTERNS)


def build_read_only_refusal(question: str) -> str:
    return (
        "I cannot make changes to your system or hardware (such as overclocking, updating BIOS/firmware, "
        "changing fan/power settings, installing drivers, or formatting drives). "
        "This assistant is strictly read-only and uses an allow-listed set of inspection commands "
        "to answer questions about your current hardware."
    )


def is_clearly_out_of_scope(question: str) -> bool:
    """Return True for clearly non-hardware questions that have no hardware keywords."""
    if infer_tools_from_keywords(question):
        return False
    return any(p.search(question) for p in OUT_OF_SCOPE_PATTERNS)


def build_out_of_scope_reply() -> str:
    return (
        "I can only answer questions about this Linux machine's hardware and basic OS facts "
        "(CPU, RAM, storage, GPU, battery, network, motherboard/BIOS, sensors, and PCI/USB devices). "
        "That question is outside my scope (reason: out_of_scope)."
    )


CLAUSE_SPLIT_RE = re.compile(
    r"(?:\?+|;|\n+|\b\d+\s*[.)]\s+|\band\b)",
    re.IGNORECASE,
)

# Compound phrases that target one specific tool rather than two separate domains.
COMPOUND_PHRASE_OVERRIDES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(cpu|gpu|nvme|ssd|board)\s+(temp|temps|temperature|temperatures|fan|fans|rpm|thermal)\b", re.IGNORECASE), "get_sensors"),
    (re.compile(r"\b(gpu|graphics|video)\s+(memory|ram|vram)\b", re.IGNORECASE), "get_gpu"),
    (re.compile(r"\b(ram|memory)\s+(speed|clock|mhz|mt/s)\b", re.IGNORECASE), "get_memory"),
)


def infer_tools_for_single_clause(clause: str) -> list[tuple[str, dict[str, str]]]:
    """Infer tools for one atomic question clause, respecting compound hardware phrases."""
    working = clause.lower().strip()
    if not working:
        return []

    matched: list[tuple[str, dict[str, str]]] = []
    seen: set[str] = set()

    for pattern, tool_name in COMPOUND_PHRASE_OVERRIDES:
        if pattern.search(working):
            if tool_name not in seen:
                matched.append((tool_name, {}))
                seen.add(tool_name)
            working = pattern.sub(" ", working)

    for tool_name, keywords in TOOL_KEYWORD_RULES:
        for kw in keywords:
            if re.search(rf"\b{re.escape(kw)}\b", working):
                if tool_name not in seen:
                    args: dict[str, str] = {}
                    if tool_name == "get_pci_usb_devices":
                        if "usb" in working and "pci" not in working:
                            args = {"bus": "usb"}
                        elif "pci" in working and "usb" not in working:
                            args = {"bus": "pci"}
                    matched.append((tool_name, args))
                    seen.add(tool_name)
                break

    return matched


def decompose_multipart_tools(question: str) -> list[tuple[str, dict[str, str]]]:
    """Decompose a multi-part question into all explicitly requested distinct tools.

    Returns an ordered list of (tool_name, args) ONLY when the question spans
    multiple distinct clauses (e.g. numbered items, multiple `?`, or `and`-joined
    sub-questions) that map to 2+ distinct tools.
    """
    clauses = [c.strip() for c in CLAUSE_SPLIT_RE.split(question) if c and c.strip()]
    if len(clauses) < 2:
        return []

    combined: list[tuple[str, dict[str, str]]] = []
    seen: set[str] = set()
    clause_tool_hits = 0
    for clause in clauses:
        clause_tools = infer_tools_for_single_clause(clause)
        if clause_tools:
            clause_tool_hits += 1
            for tool_name, args in clause_tools:
                if tool_name not in seen:
                    combined.append((tool_name, args))
                    seen.add(tool_name)

    return combined if (clause_tool_hits >= 2 and len(combined) >= 2) else []


def infer_tools_from_keywords(
    question: str,
    *,
    last_tools_used: list[str] | None = None,
) -> list[tuple[str, dict[str, str]]]:
    """Fallback keyword-to-tool router used ONLY when the LLM fails to call a tool."""
    multipart = decompose_multipart_tools(question)
    if multipart:
        return multipart

    matched = infer_tools_for_single_clause(question)

    # Follow-up carry-over ("and how much of it is free?") when no new hardware topic is named.
    if not matched and last_tools_used and FOLLOWUP_REFERENTIAL_RE.search(question.lower()):
        seen: set[str] = set()
        for prev in last_tools_used:
            if prev not in seen:
                matched.append((prev, {}))
                seen.add(prev)

    return matched


def looks_like_hardware_question(
    question: str,
    *,
    last_tools_used: list[str] | None = None,
) -> bool:
    return bool(infer_tools_from_keywords(question, last_tools_used=last_tools_used))
