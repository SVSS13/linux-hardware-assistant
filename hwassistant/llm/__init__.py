"""LLM adapter layer (local Ollama only)."""

from hwassistant.llm.base import (
    LLMClient,
    LLMReply,
    ToolCallRequest,
    strip_thinking_text,
)
from hwassistant.llm.ollama import (
    LoopbackGuardError,
    OllamaClient,
    OllamaUnavailableError,
    validate_ollama_host,
)

__all__ = [
    "LLMClient",
    "LLMReply",
    "LoopbackGuardError",
    "OllamaClient",
    "OllamaUnavailableError",
    "ToolCallRequest",
    "strip_thinking_text",
    "validate_ollama_host",
]
