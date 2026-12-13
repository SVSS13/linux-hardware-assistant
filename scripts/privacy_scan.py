#!/usr/bin/env python3
"""Scan tracked files and git history for local machine identifiers.

Gathers this machine's own identifiers at runtime (hostname, username, MAC
addresses from /sys/class/net/*/address, /etc/machine-id, and optional DIMM
serials from snapshots/dmidecode_memory.txt) and verifies NONE appear in any
tracked file or git commit history.

Reports ONLY file names / commit hashes and counts — NEVER prints identifier values.
"""

from __future__ import annotations

import argparse
import getpass
import re
import socket
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SNAPSHOT = PROJECT_ROOT / "snapshots" / "dmidecode_memory.txt"

SERIAL_PLACEHOLDERS = frozenset(
    {
        "",
        "none",
        "unknown",
        "not specified",
        "no dimm",
        "00000000",
        "0000000000",
        "ffffffff",
        "n/a",
        "to be filled by o.e.m.",
    }
)


def extract_dmidecode_serials(snapshot_path: Path) -> set[str]:
    """Extract non-placeholder Serial Number values from a dmidecode snapshot."""
    serials: set[str] = set()
    if not snapshot_path.is_file():
        return serials
    text = snapshot_path.read_text(encoding="utf-8", errors="ignore")
    for line in text.splitlines():
        if ":" not in line:
            continue
        key, _, val = line.partition(":")
        if key.strip().lower() == "serial number":
            cleaned = val.strip()
            if len(cleaned) >= 4 and cleaned.lower() not in SERIAL_PLACEHOLDERS:
                serials.add(cleaned)
    return serials


def gather_local_identifiers(snapshot_path: Path | None = None) -> dict[str, set[str]]:
    """Collect local identifiers grouped by category (values are never printed)."""
    categories: dict[str, set[str]] = {
        "username": set(),
        "hostname": set(),
        "mac": set(),
        "machine_id": set(),
        "dimm_serial": set(),
    }

    user = getpass.getuser().strip()
    if len(user) >= 3:
        categories["username"].add(user)

    host = socket.gethostname().strip()
    if len(host) >= 3:
        categories["hostname"].add(host)

    net_root = Path("/sys/class/net")
    if net_root.is_dir():
        for addr_file in net_root.glob("*/address"):
            try:
                mac = addr_file.read_text(encoding="utf-8", errors="ignore").strip()
            except OSError:
                continue
            if mac and mac != "00:00:00:00:00:00":
                categories["mac"].add(mac)

    machine_id_file = Path("/etc/machine-id")
    if machine_id_file.is_file():
        try:
            mid = machine_id_file.read_text(encoding="utf-8", errors="ignore").strip()
            if len(mid) >= 8:
                categories["machine_id"].add(mid)
        except OSError:
            pass

    snap = snapshot_path or DEFAULT_SNAPSHOT
    if snap.is_file():
        categories["dimm_serial"].update(extract_dmidecode_serials(snap))

    return categories


def _compile_patterns(categories: dict[str, set[str]]) -> list[tuple[str, re.Pattern[str]]]:
    patterns: list[tuple[str, re.Pattern[str]]] = []
    for cat, values in categories.items():
        for val in values:
            if not val:
                continue
            # Use word boundaries for short usernames/hostnames to reduce false positives on
            # unrelated substrings while still catching paths like /home/<user> and hostnames.
            if cat in ("username", "hostname") and len(val) <= 5:
                pat = re.compile(rf"(?<![A-Za-z0-9]){re.escape(val)}(?![A-Za-z0-9])", re.IGNORECASE)
            else:
                pat = re.compile(re.escape(val), re.IGNORECASE)
            patterns.append((cat, pat))
    return patterns


def scan_repository(
    repo_dir: Path,
    categories: dict[str, set[str]],
) -> dict[str, object]:
    """Scan all git-tracked files and full git commit history without printing secrets."""
    patterns = _compile_patterns(categories)

    tracked_files = subprocess.check_output(
        ["git", "-C", str(repo_dir), "ls-files"],
        text=True,
    ).splitlines()

    tracked_hits: dict[str, int] = {}
    for rel_path in tracked_files:
        fpath = repo_dir / rel_path
        if not fpath.is_file():
            continue
        content = fpath.read_text(encoding="utf-8", errors="ignore")
        count = sum(len(pat.findall(content)) for _, pat in patterns)
        if count > 0:
            tracked_hits[rel_path] = count

    history_hits: dict[str, int] = {}
    has_commits = subprocess.run(
        ["git", "-C", str(repo_dir), "rev-parse", "--verify", "HEAD"],
        capture_output=True,
        check=False,
    ).returncode == 0

    if has_commits:
        proc = subprocess.Popen(
            ["git", "-C", str(repo_dir), "log", "--all", "-p", "--format=COMMIT_HASH:%h"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            errors="ignore",
        )
        current_commit = "unknown"
        assert proc.stdout is not None
        for line in proc.stdout:
            if line.startswith("COMMIT_HASH:"):
                current_commit = line.split(":", 1)[1].strip()
                continue
            for _, pat in patterns:
                matches = pat.findall(line)
                if matches:
                    history_hits[current_commit] = history_hits.get(current_commit, 0) + len(matches)
        proc.wait()

    return {
        "repo": str(repo_dir.name),
        "tracked_files_scanned": len(tracked_files),
        "identifiers_checked_count": {k: len(v) for k, v in categories.items()},
        "tracked_hits": tracked_hits,
        "history_hits": history_hits,
        "total_hits": sum(tracked_hits.values()) + sum(history_hits.values()),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Check tracked files and git history for local machine identifiers."
    )
    parser.add_argument(
        "--repo",
        type=Path,
        default=PROJECT_ROOT,
        help="Git repository root to scan.",
    )
    parser.add_argument(
        "--snapshot",
        type=Path,
        default=DEFAULT_SNAPSHOT,
        help="Optional dmidecode snapshot file used only to extract DIMM serials for checking.",
    )
    args = parser.parse_args()

    categories = gather_local_identifiers(snapshot_path=args.snapshot)
    report = scan_repository(args.repo, categories)

    print(f"Privacy scan complete ({report['tracked_files_scanned']} tracked files scanned)")
    print(
        "Identifiers checked per category (input patterns searched, values hidden — NOT hits): "
        f"{report['identifiers_checked_count']}"
    )
    if report["tracked_hits"]:
        print("Tracked file matches (file -> hit count only):")
        for fname, cnt in sorted(report["tracked_hits"].items()):
            print(f"  {fname}: {cnt}")
    if report["history_hits"]:
        print("Git history matches (commit -> hit count only):")
        for commit, cnt in sorted(report["history_hits"].items()):
            print(f"  {commit}: {cnt}")

    total = int(report["total_hits"])
    print(f"Total leak hits: {total}")
    return 0 if total == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
