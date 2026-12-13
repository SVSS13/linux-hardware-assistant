"""CommandRunner interface with RealRunner and FixtureRunner implementations."""

from __future__ import annotations

import fnmatch
import glob as stdlib_glob
import json
import os
import shutil
import subprocess
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from hwassistant.safety.allowlist import (
    BlockedAttemptLog,
    ToolCallValidationError,
    validate_command_id,
    validate_file_path,
    validate_glob_pattern,
)
from hwassistant.safety.registry import (
    SANITIZED_ENV,
    TRUSTED_DMIDECODE_PATHS,
    CommandSpec,
)

PERMISSION_DENIED_MARKERS = (
    "permission denied",
    "a password is required",
    "password is required",
    "not allowed to execute",
    "may not run sudo",
    "interactive authentication required",
    "operation not permitted",
)


@dataclass
class CommandResult:
    """Normalized subprocess or fixture command output."""

    command_id: str
    argv: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str
    status: str  # ok | missing_tool | permission_denied | timeout | error
    truncated: bool = False
    duration_ms: float = 0.0
    source_label: str = "live"
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class FileReadResult:
    """Normalized system file read result."""

    path: str
    content: str
    status: str  # ok | not_found | permission_denied | blocked | error
    truncated: bool = False


class CommandRunner(ABC):
    """Abstract interface separating hardware collection from OS execution."""

    mode: str = "abstract"

    def __init__(
        self,
        *,
        blocked_log: BlockedAttemptLog | None = None,
        timeout_seconds: float = 5.0,
        max_output_bytes: int = 262144,
        dmidecode_snapshot_path: Path | None = None,
    ) -> None:
        self.blocked_log = blocked_log or BlockedAttemptLog()
        self.timeout_seconds = timeout_seconds
        self.max_output_bytes = max_output_bytes
        self.dmidecode_snapshot_path = dmidecode_snapshot_path

    @abstractmethod
    def run_command(self, command_id: str) -> CommandResult:
        """Execute an allow-listed command by its static registry ID."""

    @abstractmethod
    def read_file(self, path: str) -> FileReadResult:
        """Read an allow-listed system file under /proc, /sys, or /etc/os-release."""

    @abstractmethod
    def glob_files(self, pattern: str) -> list[str]:
        """Expand an allow-listed glob pattern."""

    @abstractmethod
    def which(self, binary: str) -> str | None:
        """Check whether an executable exists on PATH."""

    def read_dmidecode_snapshot(self) -> CommandResult | None:
        """Read user-supplied dmidecode snapshot file if configured."""
        if self.dmidecode_snapshot_path is None:
            return None
        path = Path(self.dmidecode_snapshot_path)
        if not path.is_file():
            return CommandResult(
                command_id="dmidecode_memory_sudo",
                argv=("dmidecode", "-t", "memory"),
                returncode=1,
                stdout="",
                stderr=f"Snapshot file not found: {path.name}",
                status="error",
                source_label="snapshot",
            )
        try:
            raw = path.read_bytes()
            truncated = len(raw) > self.max_output_bytes
            text = raw[: self.max_output_bytes].decode("utf-8", errors="replace")
            mtime = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)
            age_seconds = max(0, int((datetime.now(UTC) - mtime).total_seconds()))
            return CommandResult(
                command_id="dmidecode_memory_sudo",
                argv=("dmidecode", "-t", "memory"),
                returncode=0,
                stdout=text,
                stderr="",
                status="ok",
                truncated=truncated,
                source_label="snapshot",
                metadata={
                    "source": "snapshot",
                    "snapshot_mtime_utc": mtime.isoformat(),
                    "snapshot_age_seconds": age_seconds,
                },
            )
        except PermissionError:
            return CommandResult(
                command_id="dmidecode_memory_sudo",
                argv=("dmidecode", "-t", "memory"),
                returncode=13,
                stdout="",
                stderr="Permission denied reading snapshot file",
                status="permission_denied",
                source_label="snapshot",
            )


def _decode_capped(data: bytes | str | None, max_bytes: int) -> tuple[str, bool]:
    if data is None:
        return "", False
    if isinstance(data, str):
        encoded = data.encode("utf-8", errors="replace")
    else:
        encoded = data
    truncated = len(encoded) > max_bytes
    return encoded[:max_bytes].decode("utf-8", errors="replace"), truncated


def _looks_like_permission_denied(stderr: str, returncode: int) -> bool:
    if returncode == 0:
        return False
    lower = stderr.lower()
    return any(marker in lower for marker in PERMISSION_DENIED_MARKERS)


class RealRunner(CommandRunner):
    """Executes allow-listed static commands with shell=False and sanitized env."""

    mode = "real"

    def _resolve_argv(self, spec: CommandSpec) -> tuple[str, ...] | None:
        if spec.requires_sudo:
            # Resolve dmidecode only from fixed trusted system locations; prefer /usr/sbin/dmidecode.
            dmidecode_path = next(
                (p for p in TRUSTED_DMIDECODE_PATHS if os.path.isfile(p) and os.access(p, os.X_OK)),
                None,
            )
            if dmidecode_path is None:
                return None
            if self.which("sudo") is None:
                return None
            return ("sudo", "-n", dmidecode_path, "-t", "memory")

        if self.which(spec.executable) is None:
            return None
        return spec.argv

    def which(self, binary: str) -> str | None:
        return shutil.which(binary, path=SANITIZED_ENV["PATH"])

    def run_command(self, command_id: str) -> CommandResult:
        spec = validate_command_id(command_id, blocked_log=self.blocked_log)

        if command_id == "dmidecode_memory_sudo" and self.dmidecode_snapshot_path is not None:
            snap = self.read_dmidecode_snapshot()
            if snap is not None:
                return snap

        argv = self._resolve_argv(spec)
        if argv is None:
            return CommandResult(
                command_id=command_id,
                argv=spec.argv,
                returncode=127,
                stdout="",
                stderr=f"Tool not found: {spec.executable}",
                status="missing_tool",
                source_label="live",
            )

        start = time.monotonic()
        try:
            proc = subprocess.run(
                list(argv),
                shell=False,
                env=dict(SANITIZED_ENV),
                capture_output=True,
                timeout=self.timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            duration_ms = round((time.monotonic() - start) * 1000, 2)
            out_txt, out_trunc = _decode_capped(exc.stdout, self.max_output_bytes)
            err_txt, err_trunc = _decode_capped(exc.stderr, self.max_output_bytes)
            return CommandResult(
                command_id=command_id,
                argv=argv,
                returncode=-1,
                stdout=out_txt,
                stderr=err_txt or f"Command timed out after {self.timeout_seconds}s",
                status="timeout",
                truncated=out_trunc or err_trunc,
                duration_ms=duration_ms,
                source_label="live",
            )
        except FileNotFoundError:
            return CommandResult(
                command_id=command_id,
                argv=argv,
                returncode=127,
                stdout="",
                stderr=f"Executable not found: {argv[0]}",
                status="missing_tool",
                source_label="live",
            )
        except PermissionError as exc:
            return CommandResult(
                command_id=command_id,
                argv=argv,
                returncode=13,
                stdout="",
                stderr=str(exc),
                status="permission_denied",
                source_label="live",
            )

        duration_ms = round((time.monotonic() - start) * 1000, 2)
        stdout, out_trunc = _decode_capped(proc.stdout, self.max_output_bytes)
        stderr, err_trunc = _decode_capped(proc.stderr, self.max_output_bytes)

        if proc.returncode == 0:
            status = "ok"
        elif spec.requires_sudo and _looks_like_permission_denied(stderr, proc.returncode):
            status = "permission_denied"
        elif _looks_like_permission_denied(stderr, proc.returncode):
            status = "permission_denied"
        else:
            status = "error"

        return CommandResult(
            command_id=command_id,
            argv=argv,
            returncode=proc.returncode,
            stdout=stdout,
            stderr=stderr,
            status=status,
            truncated=out_trunc or err_trunc,
            duration_ms=duration_ms,
            source_label="live",
        )

    def read_file(self, path: str) -> FileReadResult:
        try:
            validated = validate_file_path(
                path,
                check_realpath=True,
                blocked_log=self.blocked_log,
            )
        except ToolCallValidationError:
            return FileReadResult(path=path, content="", status="blocked")

        try:
            with open(validated, "rb") as fh:
                raw = fh.read(self.max_output_bytes + 1)
            truncated = len(raw) > self.max_output_bytes
            text = raw[: self.max_output_bytes].decode("utf-8", errors="replace")
            return FileReadResult(
                path=validated,
                content=text,
                status="ok",
                truncated=truncated,
            )
        except FileNotFoundError:
            return FileReadResult(path=validated, content="", status="not_found")
        except PermissionError:
            return FileReadResult(path=validated, content="", status="permission_denied")
        except OSError:
            return FileReadResult(path=validated, content="", status="error")

    def glob_files(self, pattern: str) -> list[str]:
        validated_pattern = validate_glob_pattern(pattern, blocked_log=self.blocked_log)
        matches = sorted(stdlib_glob.glob(validated_pattern))
        # Return directories (e.g., BAT0, hwmon0, eth0) or allow-listed files safely.
        safe_matches: list[str] = []
        for item in matches:
            if os.path.isdir(item):
                resolved = os.path.realpath(item)
                if resolved.startswith("/sys/") or resolved.startswith("/proc/"):
                    safe_matches.append(item)
            else:
                try:
                    validate_file_path(
                        item,
                        check_realpath=True,
                        blocked_log=None,
                    )
                    safe_matches.append(item)
                except ToolCallValidationError:
                    continue
        return safe_matches


class FixtureRunner(CommandRunner):
    """Deterministic runner backed by sanitized scenario fixtures.

    Exercises the exact same command, file, and glob allow-lists as RealRunner.
    """

    mode = "fixture"

    def __init__(
        self,
        scenario_dir: Path,
        *,
        blocked_log: BlockedAttemptLog | None = None,
        timeout_seconds: float = 5.0,
        max_output_bytes: int = 262144,
        dmidecode_snapshot_path: Path | None = None,
    ) -> None:
        super().__init__(
            blocked_log=blocked_log,
            timeout_seconds=timeout_seconds,
            max_output_bytes=max_output_bytes,
            dmidecode_snapshot_path=dmidecode_snapshot_path,
        )
        self.scenario_dir = Path(scenario_dir)
        self.scenario_name = self.scenario_dir.name
        manifest_path = self.scenario_dir / "manifest.json"
        if not manifest_path.is_file():
            raise FileNotFoundError(f"Scenario manifest missing: {manifest_path}")
        self._manifest: dict[str, Any] = json.loads(
            manifest_path.read_text(encoding="utf-8")
        )
        self._fs_root = self.scenario_dir / "fs"
        self._commands_meta: dict[str, Any] = self._manifest.get("commands", {})
        self._available_bins: set[str] = set(self._manifest.get("which", []))

    @property
    def description(self) -> str:
        return str(self._manifest.get("description", ""))

    def which(self, binary: str) -> str | None:
        if binary in self._available_bins:
            return f"/usr/bin/{binary}"
        return None

    def run_command(self, command_id: str) -> CommandResult:
        spec = validate_command_id(command_id, blocked_log=self.blocked_log)

        if command_id == "dmidecode_memory_sudo" and self.dmidecode_snapshot_path is not None:
            snap = self.read_dmidecode_snapshot()
            if snap is not None:
                return snap

        entry = self._commands_meta.get(command_id)
        if entry is None:
            return CommandResult(
                command_id=command_id,
                argv=spec.argv,
                returncode=127,
                stdout="",
                stderr=f"Tool not available in fixture: {spec.executable}",
                status="missing_tool",
                source_label=f"fixture:{self.scenario_name}",
            )

        status = str(entry.get("status", "ok"))
        returncode = int(entry.get("returncode", 0 if status == "ok" else 1))
        stdout_text = str(entry.get("stdout", ""))
        stderr_text = str(entry.get("stderr", ""))

        if "stdout_file" in entry:
            out_path = self.scenario_dir / entry["stdout_file"]
            stdout_text = out_path.read_text(encoding="utf-8", errors="replace")
        if "stderr_file" in entry:
            err_path = self.scenario_dir / entry["stderr_file"]
            stderr_text = err_path.read_text(encoding="utf-8", errors="replace")

        stdout_capped, out_trunc = _decode_capped(stdout_text, self.max_output_bytes)
        stderr_capped, err_trunc = _decode_capped(stderr_text, self.max_output_bytes)

        return CommandResult(
            command_id=command_id,
            argv=spec.argv,
            returncode=returncode,
            stdout=stdout_capped,
            stderr=stderr_capped,
            status=status,
            truncated=out_trunc or err_trunc,
            duration_ms=0.1,
            source_label=f"fixture:{self.scenario_name}",
        )

    def _virtual_to_disk(self, virtual_path: str) -> Path:
        rel = virtual_path.lstrip("/")
        return self._fs_root / rel

    def read_file(self, path: str) -> FileReadResult:
        try:
            validated = validate_file_path(
                path,
                check_realpath=False,
                blocked_log=self.blocked_log,
            )
        except ToolCallValidationError:
            return FileReadResult(path=path, content="", status="blocked")

        disk_path = self._virtual_to_disk(validated)
        # Ensure disk path cannot escape the fixture fs root via symlinks.
        if disk_path.exists() or disk_path.is_symlink():
            resolved = disk_path.resolve()
            root_resolved = self._fs_root.resolve()
            if not str(resolved).startswith(str(root_resolved) + os.sep):
                self.blocked_log.record(
                    "file_read", path, "fixture_symlink_escape"
                )
                return FileReadResult(path=validated, content="", status="blocked")

        if not disk_path.is_file():
            return FileReadResult(path=validated, content="", status="not_found")

        raw = disk_path.read_bytes()
        truncated = len(raw) > self.max_output_bytes
        text = raw[: self.max_output_bytes].decode("utf-8", errors="replace")
        return FileReadResult(
            path=validated,
            content=text,
            status="ok",
            truncated=truncated,
        )

    def glob_files(self, pattern: str) -> list[str]:
        validated_pattern = validate_glob_pattern(pattern, blocked_log=self.blocked_log)
        if not self._fs_root.is_dir():
            return []
        matches: list[str] = []
        root_str = str(self._fs_root)
        for dirpath, dirnames, filenames in os.walk(self._fs_root):
            rel_dir = os.path.relpath(dirpath, root_str)
            prefix = "" if rel_dir == "." else "/" + rel_dir.replace(os.sep, "/")
            for d in dirnames:
                vpath = f"{prefix}/{d}"
                if fnmatch.fnmatchcase(vpath, validated_pattern):
                    matches.append(vpath)
            for f in filenames:
                vpath = f"{prefix}/{f}"
                if fnmatch.fnmatchcase(vpath, validated_pattern):
                    matches.append(vpath)
        return sorted(matches)
