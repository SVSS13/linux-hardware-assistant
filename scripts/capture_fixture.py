#!/usr/bin/env python3
"""Capture a sanitized hardware fixture from the current Linux machine.

Runs ONLY non-root allow-listed commands and allow-listed file reads via RealRunner.
NEVER runs sudo or dmidecode. Strips serials, UUIDs, MACs, hostnames, IPs, and
username paths before writing anything to disk.
"""

from __future__ import annotations

import argparse
import getpass
import json
import re
import socket
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from hwassistant.safety.registry import ALLOWED_DMI_FILES, COMMAND_REGISTRY
from hwassistant.safety.runner import RealRunner

NON_ROOT_COMMANDS = tuple(
    cid for cid, spec in COMMAND_REGISTRY.items() if not spec.requires_sudo
)

STATIC_FILES = (
    "/etc/os-release",
    "/proc/meminfo",
    "/proc/cpuinfo",
    "/proc/version",
    *(f"/sys/class/dmi/id/{f}" for f in sorted(ALLOWED_DMI_FILES)),
)

GLOBS_TO_CAPTURE = (
    "/sys/block/*/queue/rotational",
    "/sys/class/drm/card*/device/uevent",
    "/sys/class/power_supply/BAT*/*",
    "/sys/class/net/*/operstate",
    "/sys/class/net/*/speed",
    "/sys/class/hwmon/hwmon*/*",
)


def _fallback_redact(text: str, extra_tokens: list[str]) -> str:
    try:
        from hwassistant.safety.redact import redact

        return redact(text, extra_literals=extra_tokens)
    except ImportError:
        out = text
        # MAC addresses
        out = re.sub(
            r"\b(?:[0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}\b",
            "[REDACTED-MAC]",
            out,
        )
        # UUIDs
        out = re.sub(
            r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b",
            "[REDACTED-UUID]",
            out,
        )
        # IPv4
        out = re.sub(
            r"\b(?:\d{1,3}\.){3}\d{1,3}\b",
            "[REDACTED-IP]",
            out,
        )
        for tok in extra_tokens:
            if tok and len(tok) >= 2:
                out = re.sub(re.escape(tok), "[REDACTED]", out, flags=re.IGNORECASE)
        return out


def capture_fixture(output_dir: Path, description: str) -> None:
    runner = RealRunner()
    output_dir.mkdir(parents=True, exist_ok=True)
    cmd_dir = output_dir / "commands"
    cmd_dir.mkdir(exist_ok=True)
    fs_dir = output_dir / "fs"
    fs_dir.mkdir(exist_ok=True)

    username = getpass.getuser()
    hostname = socket.gethostname()
    extra_tokens = [username, hostname, f"/home/{username}"]

    available_bins: list[str] = []
    for spec in COMMAND_REGISTRY.values():
        if not spec.requires_sudo and runner.which(spec.executable):
            available_bins.append(spec.executable)

    commands_manifest: dict[str, dict[str, object]] = {}
    for cid in NON_ROOT_COMMANDS:
        res = runner.run_command(cid)
        entry: dict[str, object] = {
            "status": res.status,
            "returncode": res.returncode,
        }
        if res.stdout:
            clean_out = _fallback_redact(res.stdout, extra_tokens)
            out_path = cmd_dir / f"{cid}.stdout"
            out_path.write_text(clean_out, encoding="utf-8")
            entry["stdout_file"] = f"commands/{cid}.stdout"
        if res.stderr:
            clean_err = _fallback_redact(res.stderr, extra_tokens)
            err_path = cmd_dir / f"{cid}.stderr"
            err_path.write_text(clean_err, encoding="utf-8")
            entry["stderr_file"] = f"commands/{cid}.stderr"
        commands_manifest[cid] = entry

    # Explicitly record dmidecode as permission_denied (never invoke sudo here).
    commands_manifest["dmidecode_memory_sudo"] = {
        "status": "permission_denied",
        "returncode": 1,
        "stderr": "Captured without sudo by capture_fixture.py",
    }

    paths_to_read: set[str] = set(STATIC_FILES)
    for pattern in GLOBS_TO_CAPTURE:
        for match in runner.glob_files(pattern):
            paths_to_read.add(match)

    for vpath in sorted(paths_to_read):
        fres = runner.read_file(vpath)
        if fres.status == "ok":
            clean_content = _fallback_redact(fres.content, extra_tokens)
            target = fs_dir / vpath.lstrip("/")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(clean_content, encoding="utf-8")

    # Record wireless markers without reading sensitive files.
    for wpath in runner.glob_files("/sys/class/net/*/wireless"):
        marker = fs_dir / wpath.lstrip("/") / "marker"
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("1\n", encoding="utf-8")

    manifest = {
        "description": description,
        "which": sorted(set(available_bins)),
        "commands": commands_manifest,
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n",
        encoding="utf-8",
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Capture a sanitized non-root hardware fixture from this machine."
    )
    parser.add_argument(
        "--out",
        type=Path,
        required=True,
        help="Destination directory for the captured sanitized fixture.",
    )
    parser.add_argument(
        "--description",
        default="Sanitized non-root host capture",
        help="Short fixture description.",
    )
    args = parser.parse_args()
    capture_fixture(args.out, args.description)
    print(f"Captured sanitized fixture into {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
