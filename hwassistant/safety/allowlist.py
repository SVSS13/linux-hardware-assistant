"""Allow-list enforcement, argument validation, and blocked-attempt logging."""

from __future__ import annotations

import os
import re
from collections import deque
from collections.abc import Callable, Iterable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from hwassistant.safety.registry import (
    ALLOWED_FILE_PATTERNS,
    ALLOWED_GLOB_PATTERNS,
    COMMAND_REGISTRY,
    CommandSpec,
)

BLOCK_DEVICE_RE = re.compile(r"^[a-z0-9]+$")
FORBIDDEN_FILENAME_TOKENS = (
    "serial",
    "uuid",
    "machine-id",
    "shadow",
    "passwd",
    "sudoers",
    "id_rsa",
    "id_ed25519",
)
ALLOWED_REALPATH_PREFIXES = (
    "/proc/",
    "/sys/",
    "/etc/os-release",
    "/usr/lib/os-release",
)
CONTROL_OR_SHELL_RE = re.compile(r"[\x00-\x1f\x7f;|&$`><\\]")


class BlockedAttempt(BaseModel):
    """Record of any rejected tool call, command, or file read."""

    timestamp: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    category: str  # tool_call | command | file_read | glob | argument
    target: str
    reason: str
    raw_args: dict[str, Any] | None = None


class BlockedAttemptLog:
    """Bounded in-memory audit log for blocked safety attempts."""

    def __init__(self, max_entries: int = 200) -> None:
        self._entries: deque[BlockedAttempt] = deque(maxlen=max_entries)

    def record(
        self,
        category: str,
        target: str,
        reason: str,
        raw_args: dict[str, Any] | None = None,
    ) -> BlockedAttempt:
        safe_target = str(target)[:200]
        entry = BlockedAttempt(
            category=category,
            target=safe_target,
            reason=reason,
            raw_args=_summarize_args(raw_args) if raw_args is not None else None,
        )
        self._entries.append(entry)
        return entry

    def entries(self) -> list[BlockedAttempt]:
        return list(self._entries)

    def count(self) -> int:
        return len(self._entries)

    def clear(self) -> None:
        self._entries.clear()


def _summarize_args(raw_args: Mapping[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for idx, (key, val) in enumerate(raw_args.items()):
        if idx >= 16:
            out["__truncated__"] = True
            break
        out[str(key)[:64]] = str(val)[:128]
    return out


class ToolCallValidationError(ValueError):
    """Raised when an LLM tool call fails allow-list or schema validation."""


def validate_block_device_name(
    name: str,
    *,
    known_devices: Iterable[str] | None = None,
    blocked_log: BlockedAttemptLog | None = None,
) -> str:
    """Validate a block device identifier strictly matches ^[a-z0-9]+$ and known listing."""
    if not isinstance(name, str) or not BLOCK_DEVICE_RE.fullmatch(name):
        if blocked_log is not None:
            blocked_log.record(
                "argument",
                str(name),
                "invalid_block_device_name",
            )
        raise ToolCallValidationError(f"Invalid block device name: {name!r}")

    if known_devices is not None and name not in set(known_devices):
        if blocked_log is not None:
            blocked_log.record(
                "argument",
                name,
                "block_device_not_in_system_listing",
            )
        raise ToolCallValidationError(
            f"Block device {name!r} not present in system listing"
        )
    return name


def validate_command_id(
    command_id: str,
    *,
    blocked_log: BlockedAttemptLog | None = None,
) -> CommandSpec:
    """Look up an exact static CommandSpec or reject and log."""
    if not isinstance(command_id, str) or command_id not in COMMAND_REGISTRY:
        if blocked_log is not None:
            blocked_log.record(
                "command",
                str(command_id),
                "command_not_in_allowlist",
            )
        raise ToolCallValidationError(f"Command not in allow-list: {command_id!r}")
    return COMMAND_REGISTRY[command_id]


def validate_glob_pattern(
    pattern: str,
    *,
    blocked_log: BlockedAttemptLog | None = None,
) -> str:
    """Verify a glob pattern is in the exact static allow-list."""
    if not isinstance(pattern, str) or pattern not in ALLOWED_GLOB_PATTERNS:
        if blocked_log is not None:
            blocked_log.record(
                "glob",
                str(pattern),
                "glob_pattern_not_in_allowlist",
            )
        raise ToolCallValidationError(f"Glob pattern not in allow-list: {pattern!r}")
    return pattern


def validate_file_path(
    path: str,
    *,
    realpath_resolver: Callable[[str], str] | None = None,
    check_realpath: bool = True,
    blocked_log: BlockedAttemptLog | None = None,
) -> str:
    """Validate that a system file path is allow-listed and does not escape via symlinks."""
    if not isinstance(path, str) or not path.startswith("/"):
        if blocked_log is not None:
            blocked_log.record("file_read", str(path), "non_absolute_path")
        raise ToolCallValidationError(f"Non-absolute file path rejected: {path!r}")

    if ".." in Path(path).parts or "\x00" in path:
        if blocked_log is not None:
            blocked_log.record("file_read", path, "path_traversal_or_null_byte")
        raise ToolCallValidationError(f"Path traversal rejected: {path!r}")

    basename_lower = os.path.basename(path).lower()
    if basename_lower == "address" or any(
        tok in basename_lower for tok in FORBIDDEN_FILENAME_TOKENS
    ):
        if blocked_log is not None:
            blocked_log.record("file_read", path, "forbidden_sensitive_filename")
        raise ToolCallValidationError(f"Sensitive file blocked: {path!r}")

    if not any(pat.fullmatch(path) for pat in ALLOWED_FILE_PATTERNS):
        if blocked_log is not None:
            blocked_log.record("file_read", path, "file_not_in_allowlist")
        raise ToolCallValidationError(f"File path not in allow-list: {path!r}")

    if check_realpath:
        resolver = realpath_resolver or os.path.realpath
        resolved = resolver(path)
        resolved_base = os.path.basename(resolved).lower()
        if resolved_base == "address" or any(
            tok in resolved_base for tok in FORBIDDEN_FILENAME_TOKENS
        ):
            if blocked_log is not None:
                blocked_log.record(
                    "file_read", path, "symlink_target_sensitive_filename"
                )
            raise ToolCallValidationError(
                f"Symlink target blocked for {path!r}"
            )
        if not any(
            resolved == prefix or resolved.startswith(prefix)
            for prefix in ALLOWED_REALPATH_PREFIXES
        ):
            if blocked_log is not None:
                blocked_log.record("file_read", path, "symlink_escape_outside_allowlist")
            raise ToolCallValidationError(
                f"Symlink escape blocked: {path!r} -> {resolved!r}"
            )

    return path


class ToolCallValidator:
    """Validates LLM tool calls against registered tool names and strict enum schemas.

    No free-text arguments are permitted; unknown tools and invalid arguments are
    rejected BEFORE any tool handler runs and recorded in BlockedAttemptLog.
    """

    def __init__(
        self,
        tool_schemas: Mapping[str, Mapping[str, frozenset[str]]],
        blocked_log: BlockedAttemptLog | None = None,
    ) -> None:
        """Initialize with mapping: tool_name -> {arg_name: allowed_enum_values}."""
        self._tool_schemas = {
            name: {arg: frozenset(vals) for arg, vals in args.items()}
            for name, args in tool_schemas.items()
        }
        self.blocked_log = blocked_log or BlockedAttemptLog()

    def validate(
        self,
        tool_name: Any,
        arguments: Any = None,
    ) -> tuple[str, dict[str, str]]:
        """Validate a tool invocation, returning (tool_name, validated_args)."""
        if not isinstance(tool_name, str) or not tool_name:
            self.blocked_log.record(
                "tool_call",
                str(tool_name),
                "invalid_tool_name_type",
                raw_args=arguments if isinstance(arguments, dict) else None,
            )
            raise ToolCallValidationError(f"Invalid tool name: {tool_name!r}")

        if CONTROL_OR_SHELL_RE.search(tool_name) or tool_name not in self._tool_schemas:
            self.blocked_log.record(
                "tool_call",
                tool_name,
                "unknown_tool_name",
                raw_args=arguments if isinstance(arguments, dict) else None,
            )
            raise ToolCallValidationError(f"Unknown tool: {tool_name!r}")

        if arguments is None:
            arguments = {}
        if not isinstance(arguments, dict):
            self.blocked_log.record(
                "tool_call",
                tool_name,
                "arguments_not_object",
                raw_args={"value": str(arguments)[:128]},
            )
            raise ToolCallValidationError("Tool arguments must be a JSON object")

        allowed_args = self._tool_schemas[tool_name]
        validated: dict[str, str] = {}
        for key, value in arguments.items():
            if not isinstance(key, str) or key not in allowed_args:
                self.blocked_log.record(
                    "tool_call",
                    tool_name,
                    f"unexpected_argument:{key}",
                    raw_args=arguments,
                )
                raise ToolCallValidationError(
                    f"Unexpected argument {key!r} for tool {tool_name!r}"
                )
            if not isinstance(value, str) or value not in allowed_args[key]:
                self.blocked_log.record(
                    "tool_call",
                    tool_name,
                    f"invalid_enum_value:{key}",
                    raw_args=arguments,
                )
                raise ToolCallValidationError(
                    f"Invalid value {value!r} for argument {key!r} on tool {tool_name!r}"
                )
            validated[key] = value

        return tool_name, validated
