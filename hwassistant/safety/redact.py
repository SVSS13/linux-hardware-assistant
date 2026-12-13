"""Privacy redaction for fixtures, exported transcripts, and logs."""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Iterable
from typing import Any

# Colon or hyphen separated 6-octet MAC (does NOT match HH:MM:SS timestamps).
MAC_COLON_HYPHEN_RE = re.compile(
    r"(?<![0-9a-fA-F:-])(?:[0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}(?![0-9a-fA-F:-])"
)
# Cisco dotted MAC: aabb.ccdd.eeff
MAC_DOT_RE = re.compile(
    r"(?<![0-9a-fA-F.])[0-9a-fA-F]{4}\.[0-9a-fA-F]{4}\.[0-9a-fA-F]{4}(?![0-9a-fA-F.])"
)
# RFC 4122 UUID even when embedded inside longer identifiers (e.g. foo_UUID_bar).
UUID_RE = re.compile(
    r"(?<![0-9a-fA-F])[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}(?![0-9a-fA-F])"
)
# Labeled serial number / asset tag / part number / machine-id values.
LABELED_SERIAL_RE = re.compile(
    r"(?i)(\b(?:serial\s*(?:number|no\.?)?|asset\s*tag|part\s*number|s/n|machine[-_ ]id)\s*[:=]\s*)([^\r\n,;]+)"
)
# IPv4 addresses.
IPV4_RE = re.compile(
    r"(?<![0-9.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![0-9.])"
)
# Candidate IPv6 tokens validated via stdlib ipaddress.IPv6Address to avoid false positives on timestamps.
IPV6_CANDIDATE_RE = re.compile(
    r"(?<![0-9a-fA-F:])(?:[0-9a-fA-F]{0,4}:){2,7}[0-9a-fA-F]{0,4}(?:%[A-Za-z0-9_.-]+)?(?![0-9a-fA-F:])"
)
# /home/<username> or /Users/<username>
HOME_PATH_RE = re.compile(r"(/home/|/Users/)([A-Za-z0-9._-]+)")

LOOPBACK_IPV4 = frozenset({"127.0.0.1", "0.0.0.0"})
LOOPBACK_IPV6 = frozenset({"::1"})


def redact(
    text: str,
    *,
    extra_literals: Iterable[str] | None = None,
    preserve_loopback: bool = True,
) -> str:
    """Redact MACs, UUIDs, labeled serials, IPs, home usernames, and custom literals."""
    if not text:
        return text

    out = text

    # 1. Explicit literals (hostnames, usernames, known serials) sorted longest-first.
    if extra_literals:
        cleaned_literals = sorted(
            {s for s in extra_literals if isinstance(s, str) and len(s) >= 2},
            key=len,
            reverse=True,
        )
        for lit in cleaned_literals:
            out = re.sub(re.escape(lit), "[REDACTED]", out, flags=re.IGNORECASE)

    # 2. Labeled serials / asset tags / part numbers.
    out = LABELED_SERIAL_RE.sub(r"\1[REDACTED-SERIAL]", out)

    # 3. UUIDs (before MACs/IPs so hex segments aren't partially eaten).
    out = UUID_RE.sub("[REDACTED-UUID]", out)

    # 4. MAC addresses (colon, hyphen, and Cisco dot notation).
    out = MAC_COLON_HYPHEN_RE.sub("[REDACTED-MAC]", out)
    out = MAC_DOT_RE.sub("[REDACTED-MAC]", out)

    # 5. IPv4 addresses (optionally preserving loopback 127.0.0.1).
    def _replace_ipv4(match: re.Match[str]) -> str:
        ip = match.group(0)
        if preserve_loopback and ip in LOOPBACK_IPV4:
            return ip
        return "[REDACTED-IP]"

    out = IPV4_RE.sub(_replace_ipv4, out)

    # 6. IPv6 addresses (validated via stdlib ipaddress; preserves ::1 if configured).
    def _replace_ipv6(match: re.Match[str]) -> str:
        token = match.group(0)
        addr_part = token.split("%", 1)[0]
        try:
            parsed = ipaddress.IPv6Address(addr_part)
        except ValueError:
            return token
        if preserve_loopback and (str(parsed) in LOOPBACK_IPV6 or parsed.is_loopback):
            return token
        return "[REDACTED-IP]"

    out = IPV6_CANDIDATE_RE.sub(_replace_ipv6, out)

    # 7. User home directory paths.
    out = HOME_PATH_RE.sub(r"\1[REDACTED-USER]", out)

    return out


def redact_structure(
    obj: Any,
    *,
    extra_literals: Iterable[str] | None = None,
    preserve_loopback: bool = True,
) -> Any:
    """Recursively redact strings in dicts, lists, and tuples."""
    if isinstance(obj, str):
        return redact(
            obj,
            extra_literals=extra_literals,
            preserve_loopback=preserve_loopback,
        )
    if isinstance(obj, list):
        return [
            redact_structure(
                item,
                extra_literals=extra_literals,
                preserve_loopback=preserve_loopback,
            )
            for item in obj
        ]
    if isinstance(obj, dict):
        return {
            k: redact_structure(
                v,
                extra_literals=extra_literals,
                preserve_loopback=preserve_loopback,
            )
            for k, v in obj.items()
        }
    return obj
