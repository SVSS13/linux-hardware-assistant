"""Safety core: static command registry, allow-lists, and isolated runners."""

from hwassistant.safety.allowlist import (
    BlockedAttempt,
    BlockedAttemptLog,
    ToolCallValidationError,
    ToolCallValidator,
    validate_block_device_name,
    validate_command_id,
    validate_file_path,
    validate_glob_pattern,
)
from hwassistant.safety.registry import (
    ALLOWED_DMI_FILES,
    ALLOWED_FILE_PATTERNS,
    ALLOWED_GLOB_PATTERNS,
    COMMAND_REGISTRY,
    SUDO_COMMAND_IDS,
    CommandSpec,
)
from hwassistant.safety.runner import (
    CommandResult,
    CommandRunner,
    FileReadResult,
    FixtureRunner,
    RealRunner,
)

__all__ = [
    "ALLOWED_DMI_FILES",
    "ALLOWED_FILE_PATTERNS",
    "ALLOWED_GLOB_PATTERNS",
    "BlockedAttempt",
    "BlockedAttemptLog",
    "COMMAND_REGISTRY",
    "CommandResult",
    "CommandRunner",
    "CommandSpec",
    "FileReadResult",
    "FixtureRunner",
    "RealRunner",
    "SUDO_COMMAND_IDS",
    "ToolCallValidationError",
    "ToolCallValidator",
    "validate_block_device_name",
    "validate_command_id",
    "validate_file_path",
    "validate_glob_pattern",
]
