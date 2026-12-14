"""Abstract LLM client interface and normalized reply structures."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, Field

THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.IGNORECASE | re.DOTALL)
UNMATCHED_CLOSE_THINK_RE = re.compile(r"^.*?</think>\s*", re.IGNORECASE | re.DOTALL)
UNCLOSED_OPEN_THINK_RE = re.compile(r"<think>.*$", re.IGNORECASE | re.DOTALL)


def strip_thinking_text(text: str) -> str:
    """Strip any <think>...</think> blocks or orphaned closing </think> reasoning from answers."""
    if not text:
        return ""
    cleaned = THINK_BLOCK_RE.sub("", text)
    if "</think>" in cleaned.lower():
        cleaned = UNMATCHED_CLOSE_THINK_RE.sub("", cleaned)
    if "<think>" in cleaned.lower():
        cleaned = UNCLOSED_OPEN_THINK_RE.sub("", cleaned)
    return cleaned.strip()


class ToolCallRequest(BaseModel):
    """A single structured tool call requested by the model."""

    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    call_id: str | None = None


class LLMReply(BaseModel):
    """Normalized model reply from LLMClient.chat()."""

    content: str = ""
    raw_content: str = ""
    thinking: str | None = None
    done_reason: str | None = None
    truncated_thinking: bool = False
    tool_calls: list[ToolCallRequest] = Field(default_factory=list)
    model: str = ""
    latency_ms: float = 0.0
    prompt_eval_count: int = 0
    eval_count: int = 0
    raw_message: dict[str, Any] = Field(default_factory=dict)


class LLMClient(ABC):
    """Minimal LLM adapter interface; only local Ollama is implemented."""

    @abstractmethod
    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMReply:
        """Send chat messages and optional tool schemas, returning a normalized LLMReply."""

    def chat_stream(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        on_token: Any = None,
    ) -> LLMReply:
        """Stream assistant tokens via on_token callback when supported; falls back to chat()."""
        reply = self.chat(messages, tools=tools)
        if on_token is not None and reply.content and not reply.tool_calls:
            on_token(reply.content)
        return reply
