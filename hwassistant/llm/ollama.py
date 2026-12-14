"""Local-only Ollama REST API adapter with loopback guard and readiness backoff."""

from __future__ import annotations

import ipaddress
import json
import logging
import time
import warnings
from typing import Any
from urllib.parse import urlparse

import httpx

from hwassistant.llm.base import (
    LLMClient,
    LLMReply,
    ToolCallRequest,
    strip_thinking_text,
)

logger = logging.getLogger(__name__)


class LoopbackGuardError(ValueError):
    """Raised when a non-loopback Ollama host is configured without --allow-remote."""


class OllamaUnavailableError(RuntimeError):
    """Raised when the local Ollama service cannot be reached after retries."""


def is_loopback_hostname(hostname: str | None) -> bool:
    """Return True only for localhost, 127.0.0.0/8, or ::1."""
    if not hostname:
        return False
    lower = hostname.strip().lower().rstrip(".")
    if lower == "localhost":
        return True
    try:
        ip = ipaddress.ip_address(lower)
        return ip.is_loopback
    except ValueError:
        return False


def validate_ollama_host(
    host: str,
    *,
    allow_remote: bool = False,
) -> tuple[str, bool]:
    """Validate OLLAMA_HOST is loopback or unix socket unless allow_remote=True.

    Returns (normalized_host, is_remote).
    """
    cleaned = host.strip()
    if not cleaned:
        raise LoopbackGuardError("OLLAMA_HOST cannot be empty.")

    # Support Unix domain sockets directly (local-only by definition).
    if cleaned.startswith("unix://") or cleaned.startswith("/"):
        return cleaned, False

    if "://" not in cleaned:
        cleaned = f"http://{cleaned}"

    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https"):
        raise LoopbackGuardError(
            f"Unsupported OLLAMA_HOST scheme {parsed.scheme!r}; expected http, https, or unix."
        )

    if is_loopback_hostname(parsed.hostname):
        return cleaned.rstrip("/"), False

    if not allow_remote:
        raise LoopbackGuardError(
            f"Refusing non-loopback OLLAMA_HOST {cleaned!r}. "
            "Hardware data must stay local (127.0.0.0/8, ::1, localhost, or unix socket). "
            "Pass --allow-remote to override explicitly."
        )

    msg = (
        f"WARNING: --allow-remote enabled for non-loopback OLLAMA_HOST ({cleaned}). "
        "Hardware inspection data will leave this machine!"
    )
    logger.warning(msg)
    warnings.warn(msg, UserWarning, stacklevel=2)
    return cleaned.rstrip("/"), True


class OllamaClient(LLMClient):
    """Direct httpx client for Ollama's /api/chat REST API (no LangChain/frameworks)."""

    def __init__(
        self,
        *,
        host: str = "http://127.0.0.1:11434",
        model: str = "qwen3:4b",
        temperature: float = 0.0,
        num_ctx: int = 8192,
        num_predict: int = 1024,
        repeat_penalty: float = 1.1,
        keep_alive: str = "10m",
        think: bool | None = False,
        timeout_seconds: float = 60.0,
        readiness_retries: int = 5,
        readiness_backoff_seconds: float = 0.5,
        allow_remote: bool = False,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        normalized_host, is_remote = validate_ollama_host(host, allow_remote=allow_remote)
        self.host = normalized_host
        self.is_remote = is_remote
        self.model = model
        self.temperature = float(temperature)
        self.num_ctx = int(num_ctx)
        self.num_predict = int(num_predict)
        self.repeat_penalty = float(repeat_penalty)
        self.keep_alive = keep_alive
        self.think = think
        self.timeout_seconds = float(timeout_seconds)
        self.readiness_retries = int(readiness_retries)
        self.readiness_backoff_seconds = float(readiness_backoff_seconds)
        self._transport = transport

        if self.host.startswith("unix://"):
            uds_path = self.host[len("unix://") :]
            self._base_url = "http://localhost"
            self._transport = transport or httpx.HTTPTransport(uds=uds_path)
        elif self.host.startswith("/"):
            self._base_url = "http://localhost"
            self._transport = transport or httpx.HTTPTransport(uds=self.host)
        else:
            self._base_url = self.host

    def _client(self, timeout: float | None = None) -> httpx.Client:
        return httpx.Client(
            base_url=self._base_url,
            timeout=timeout or self.timeout_seconds,
            transport=self._transport,
        )

    def wait_until_ready(
        self,
        *,
        retries: int | None = None,
        backoff_seconds: float | None = None,
    ) -> dict[str, Any]:
        """Poll GET /api/tags with retry and exponential backoff until Ollama responds."""
        max_attempts = max(1, retries if retries is not None else self.readiness_retries)
        base_delay = (
            backoff_seconds
            if backoff_seconds is not None
            else self.readiness_backoff_seconds
        )
        last_error: Exception | None = None
        for attempt in range(max_attempts):
            try:
                with self._client(timeout=min(5.0, self.timeout_seconds)) as client:
                    resp = client.get("/api/tags")
                    resp.raise_for_status()
                    data = resp.json()
                    if isinstance(data, dict):
                        return data
                    return {"models": []}
            except (httpx.HTTPError, ValueError) as exc:
                last_error = exc
                if attempt + 1 < max_attempts:
                    time.sleep(base_delay * (2**attempt))

        raise OllamaUnavailableError(
            f"Ollama is not reachable at {self.host} after {max_attempts} attempt(s). "
            f"Start it with `ollama serve` (last error: {last_error})."
        )

    def list_models(self) -> list[str]:
        """Return installed model names from GET /api/tags."""
        data = self.wait_until_ready(retries=2, backoff_seconds=0.2)
        models = data.get("models") or []
        return [str(m.get("name", "")) for m in models if isinstance(m, dict) and m.get("name")]

    def show_model(self, model: str | None = None) -> dict[str, Any]:
        """Fetch model capabilities and metadata from POST /api/show."""
        target = model or self.model
        try:
            with self._client(timeout=min(15.0, self.timeout_seconds)) as client:
                resp = client.post("/api/show", json={"name": target})
                resp.raise_for_status()
                return resp.json()
        except httpx.HTTPError as exc:
            raise OllamaUnavailableError(
                f"Failed to inspect model {target!r} on {self.host}: {exc}"
            ) from exc

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMReply:
        """Send POST /api/chat with explicit temperature=0, num_ctx, keep_alive, and tools."""
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "keep_alive": self.keep_alive,
            "options": {
                "temperature": self.temperature,
                "num_ctx": self.num_ctx,
                "num_predict": self.num_predict,
                "repeat_penalty": self.repeat_penalty,
            },
        }
        if self.think is not None:
            payload["think"] = self.think
        if tools:
            payload["tools"] = tools

        start = time.monotonic()
        try:
            with self._client() as client:
                resp = client.post("/api/chat", json=payload)
                resp.raise_for_status()
                body = resp.json()
        except httpx.HTTPError as exc:
            raise OllamaUnavailableError(
                f"Ollama /api/chat request failed on {self.host} for model {self.model!r}: {exc}"
            ) from exc

        latency_ms = round((time.monotonic() - start) * 1000.0, 1)
        message = body.get("message") if isinstance(body, dict) else {}
        if not isinstance(message, dict):
            message = {}

        raw_content = str(message.get("content") or "")
        thinking = message.get("thinking")
        thinking_str = str(thinking) if thinking else None
        done_reason = str(body.get("done_reason") or "") or None
        truncated_thinking = False

        # Guard against Ollama 0.30.5 think=False truncation: if generation hit num_predict
        # (done_reason == "length") before emitting `</think>`, raw_content is untagged
        # internal reasoning, NOT a user-facing answer.
        if (
            self.think is False
            and done_reason == "length"
            and raw_content
            and "</think>" not in raw_content.lower()
            and not message.get("tool_calls")
        ):
            thinking_str = raw_content
            clean_content = ""
            truncated_thinking = True
        else:
            clean_content = strip_thinking_text(raw_content)

        parsed_calls: list[ToolCallRequest] = []
        raw_tool_calls = message.get("tool_calls") or []
        if isinstance(raw_tool_calls, list):
            for idx, call in enumerate(raw_tool_calls):
                if not isinstance(call, dict):
                    continue
                fn = call.get("function") if isinstance(call.get("function"), dict) else {}
                name = fn.get("name")
                if not isinstance(name, str) or not name:
                    continue
                raw_args = fn.get("arguments", {})
                if isinstance(raw_args, str):
                    try:
                        decoded = json.loads(raw_args)
                        args_dict = decoded if isinstance(decoded, dict) else {}
                    except json.JSONDecodeError:
                        args_dict = {}
                elif isinstance(raw_args, dict):
                    args_dict = raw_args
                else:
                    args_dict = {}
                parsed_calls.append(
                    ToolCallRequest(
                        name=name,
                        arguments=args_dict,
                        call_id=str(call.get("id") or f"call_{idx}"),
                    )
                )

        return LLMReply(
            content=clean_content,
            raw_content=raw_content,
            thinking=thinking_str,
            done_reason=done_reason,
            truncated_thinking=truncated_thinking,
            tool_calls=parsed_calls,
            model=str(body.get("model") or self.model),
            latency_ms=latency_ms,
            prompt_eval_count=int(body.get("prompt_eval_count") or 0),
            eval_count=int(body.get("eval_count") or 0),
            raw_message=message,
        )

    def chat_stream(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        on_token: Any = None,
    ) -> LLMReply:
        """Stream POST /api/chat NDJSON while suppressing thinking text and collecting tool_calls."""
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "keep_alive": self.keep_alive,
            "options": {
                "temperature": self.temperature,
                "num_ctx": self.num_ctx,
                "num_predict": self.num_predict,
                "repeat_penalty": self.repeat_penalty,
            },
        }
        if self.think is not None:
            payload["think"] = self.think
        if tools:
            payload["tools"] = tools

        start = time.monotonic()
        raw_parts: list[str] = []
        thinking_parts: list[str] = []
        parsed_calls: list[ToolCallRequest] = []
        prompt_eval_count = 0
        eval_count = 0
        model_name = self.model

        # Thinking-aware stream buffer: qwen3:4b under think=False can emit reasoning
        # followed by `</think>\n\n<answer>`. Buffer until reasoning closes before emitting.
        buffer = ""
        think_closed = False
        emitted_any = False

        try:
            with self._client() as client:
                with client.stream("POST", "/api/chat", json=payload) as resp:
                    resp.raise_for_status()
                    for line in resp.iter_lines():
                        if not line:
                            continue
                        chunk = json.loads(line)
                        if not isinstance(chunk, dict):
                            continue
                        if chunk.get("model"):
                            model_name = str(chunk["model"])
                        msg = chunk.get("message") or {}
                        if isinstance(msg, dict):
                            if msg.get("thinking"):
                                thinking_parts.append(str(msg["thinking"]))
                                think_closed = True
                            raw_tcs = msg.get("tool_calls") or []
                            if isinstance(raw_tcs, list):
                                for idx, call in enumerate(raw_tcs):
                                    if not isinstance(call, dict):
                                        continue
                                    fn = call.get("function") if isinstance(call.get("function"), dict) else {}
                                    name = fn.get("name")
                                    if not isinstance(name, str) or not name:
                                        continue
                                    raw_args = fn.get("arguments", {})
                                    if isinstance(raw_args, str):
                                        try:
                                            decoded = json.loads(raw_args)
                                            args_dict = decoded if isinstance(decoded, dict) else {}
                                        except json.JSONDecodeError:
                                            args_dict = {}
                                    elif isinstance(raw_args, dict):
                                        args_dict = raw_args
                                    else:
                                        args_dict = {}
                                    parsed_calls.append(
                                        ToolCallRequest(
                                            name=name,
                                            arguments=args_dict,
                                            call_id=str(call.get("id") or f"call_{len(parsed_calls) + idx}"),
                                        )
                                    )
                            piece = str(msg.get("content") or "")
                            if piece:
                                raw_parts.append(piece)
                                if on_token is not None and not parsed_calls:
                                    if think_closed:
                                        piece_to_emit = piece.lstrip("\n") if not emitted_any else piece
                                        if piece_to_emit:
                                            on_token(piece_to_emit)
                                            emitted_any = True
                                    else:
                                        buffer += piece
                                        lower_buf = buffer.lower()
                                        close_idx = lower_buf.find("</think>")
                                        if close_idx != -1:
                                            think_closed = True
                                            after = buffer[close_idx + len("</think>") :].lstrip()
                                            buffer = ""
                                            if after:
                                                on_token(after)
                                                emitted_any = True
                        if chunk.get("done"):
                            prompt_eval_count = int(chunk.get("prompt_eval_count") or 0)
                            eval_count = int(chunk.get("eval_count") or 0)
        except httpx.HTTPError as exc:
            raise OllamaUnavailableError(
                f"Ollama streaming /api/chat failed on {self.host} for model {self.model!r}: {exc}"
            ) from exc

        raw_content = "".join(raw_parts)
        clean_content = strip_thinking_text(raw_content)
        if on_token is not None and not parsed_calls and not think_closed and clean_content:
            on_token(clean_content)

        latency_ms = round((time.monotonic() - start) * 1000.0, 1)
        return LLMReply(
            content=clean_content,
            raw_content=raw_content,
            thinking="".join(thinking_parts) or None,
            tool_calls=parsed_calls,
            model=model_name,
            latency_ms=latency_ms,
            prompt_eval_count=prompt_eval_count,
            eval_count=eval_count,
            raw_message={"role": "assistant", "content": raw_content},
        )
