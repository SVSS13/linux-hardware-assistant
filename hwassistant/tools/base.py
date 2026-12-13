"""Tool envelope schema, strict enum tool specs, and guarded ToolRegistry."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field

from hwassistant.safety.allowlist import BlockedAttemptLog, ToolCallValidator
from hwassistant.safety.runner import CommandRunner

EnvelopeStatus = Literal[
    "ok",
    "partial",
    "missing_tool",
    "permission_denied",
    "unsupported",
    "error",
]
ConfidenceLevel = Literal["high", "medium", "low"]
UnknownReason = Literal[
    "tool_missing",
    "permission_denied",
    "unsupported_hardware",
    "not_collectable",
]


class ToolEnvelope(BaseModel):
    """Normalized return envelope shared by every hardware inspection tool."""

    tool: str
    status: EnvelopeStatus
    data: dict[str, Any] = Field(default_factory=dict)
    notes: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    confidence: ConfidenceLevel = "high"
    unknown_reasons: list[UnknownReason] = Field(default_factory=list)


ToolHandler = Callable[[CommandRunner, dict[str, str]], ToolEnvelope]


@dataclass(frozen=True)
class ToolDefinition:
    """Typed domain tool definition with strict enum-only arguments."""

    name: str
    description: str
    handler: ToolHandler
    enum_args: dict[str, tuple[str, ...]] = field(default_factory=dict)
    arg_descriptions: dict[str, str] = field(default_factory=dict)
    cache_class: Literal["static", "dynamic"] = "static"

    def to_ollama_schema(self) -> dict[str, Any]:
        properties: dict[str, Any] = {}
        for arg_name, allowed in self.enum_args.items():
            properties[arg_name] = {
                "type": "string",
                "enum": list(allowed),
                "description": self.arg_descriptions.get(arg_name, ""),
            }
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": [],
                    "additionalProperties": False,
                },
            },
        }


class ToolRegistry:
    """Registry that validates every tool call before executing its handler."""

    def __init__(
        self,
        tools: list[ToolDefinition],
        blocked_log: BlockedAttemptLog | None = None,
    ) -> None:
        self._tools: dict[str, ToolDefinition] = {t.name: t for t in tools}
        self.blocked_log = blocked_log or BlockedAttemptLog()
        self._validator = ToolCallValidator(
            tool_schemas={
                t.name: {k: frozenset(v) for k, v in t.enum_args.items()}
                for t in tools
            },
            blocked_log=self.blocked_log,
        )

    def names(self) -> list[str]:
        return list(self._tools.keys())

    def get(self, name: str) -> ToolDefinition | None:
        return self._tools.get(name)

    def definitions(self) -> list[ToolDefinition]:
        return list(self._tools.values())

    def ollama_tools(self) -> list[dict[str, Any]]:
        return [t.to_ollama_schema() for t in self._tools.values()]

    def dispatch(
        self,
        tool_name: Any,
        arguments: Any,
        runner: CommandRunner,
    ) -> ToolEnvelope:
        """Validate tool name + enum args against allow-list, then run handler."""
        validated_name, validated_args = self._validator.validate(tool_name, arguments)
        tool_def = self._tools[validated_name]
        return tool_def.handler(runner, validated_args)
