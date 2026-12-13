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
from hwassistant.safety.redact import redact, redact_structure
from hwassistant.safety.runner import (
    CommandResult,
    CommandRunner,
    FileReadResult,
    FixtureRunner,
    RealRunner,
)
from hwassistant.safety.sanitize import (
    DELIMITER_END,
    DELIMITER_START,
    sanitize_string,
    sanitize_tool_data,
    wrap_untrusted_tool_output,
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
    "DELIMITER_END",
    "DELIMITER_START",
    "FileReadResult",
    "FixtureRunner",
    "RealRunner",
    "SUDO_COMMAND_IDS",
    "ToolCallValidationError",
    "ToolCallValidator",
    "redact",
    "redact_structure",
    "sanitize_string",
    "sanitize_tool_data",
    "validate_block_device_name",
    "validate_command_id",
    "validate_file_path",
    "validate_glob_pattern",
    "wrap_untrusted_tool_output",
]
