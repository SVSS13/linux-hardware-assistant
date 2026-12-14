"""Tests for Ollama adapter: loopback guard, no-egress socket check, backoff, and think stripping."""

from __future__ import annotations

import json
import socket
import warnings
from typing import Any

import httpx
import pytest

from hwassistant.llm.base import strip_thinking_text
from hwassistant.llm.ollama import (
    LoopbackGuardError,
    OllamaClient,
    OllamaUnavailableError,
    is_loopback_hostname,
    validate_ollama_host,
)
from hwassistant.tools import build_default_registry


@pytest.mark.parametrize(
    "host",
    [
        "http://127.0.0.1:11434",
        "http://localhost:11434",
        "http://[::1]:11434",
        "http://127.0.0.2:11434",
        "unix:///tmp/ollama.sock",
        "/var/run/ollama.sock",
    ],
)
def test_loopback_guard_accepts_loopback_and_unix_sockets(host: str) -> None:
    normalized, is_remote = validate_ollama_host(host, allow_remote=False)
    assert normalized
    assert is_remote is False


@pytest.mark.parametrize(
    "remote_host",
    [
        "http://192.168.1.50:11434",
        "http://10.0.0.2:11434",
        "https://api.openai.com",
        "http://0.0.0.0:11434",
        "http://example.com:11434",
        "ftp://127.0.0.1:11434",
        "",
    ],
)
def test_loopback_guard_refuses_non_loopback_hosts(remote_host: str) -> None:
    with pytest.raises(LoopbackGuardError):
        validate_ollama_host(remote_host, allow_remote=False)


def test_allow_remote_emits_loud_warning() -> None:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        normalized, is_remote = validate_ollama_host(
            "http://192.168.1.50:11434",
            allow_remote=True,
        )
    assert normalized == "http://192.168.1.50:11434"
    assert is_remote is True
    assert any("allow-remote" in str(w.message) for w in caught)


def test_no_non_loopback_socket_egress_during_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fail if any socket.connect targets a non-loopback address."""
    attempted_remote: list[object] = []
    real_connect = socket.socket.connect

    def guarded_connect(self: socket.socket, address: Any) -> Any:
        if isinstance(address, tuple) and address:
            host = str(address[0])
            if not is_loopback_hostname(host):
                attempted_remote.append(address)
                raise AssertionError(f"Non-loopback egress attempted: {address!r}")
        return real_connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)

    # 1. Trying to configure a remote host is blocked before any socket is created.
    with pytest.raises(LoopbackGuardError):
        OllamaClient(host="https://api.example.com")
    assert attempted_remote == []

    # 2. Full mock chat cycle against loopback never touches any non-loopback socket.
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "127.0.0.1"
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen3:4b"}]})
        if request.url.path == "/api/chat":
            body = json.loads(request.content.decode("utf-8"))
            assert body["options"]["temperature"] == 0.0
            assert body["think"] is False
            return httpx.Response(
                200,
                json={
                    "model": "qwen3:4b",
                    "message": {
                        "role": "assistant",
                        "content": "",
                        "tool_calls": [
                            {"function": {"name": "get_memory", "arguments": {}}}
                        ],
                    },
                },
            )
        return httpx.Response(404)

    client = OllamaClient(
        host="http://127.0.0.1:11434",
        model="qwen3:4b",
        temperature=0.0,
        think=False,
        transport=httpx.MockTransport(handler),
    )
    assert client.list_models() == ["qwen3:4b"]
    reply = client.chat(
        [{"role": "user", "content": "How much RAM do I have?"}],
        tools=build_default_registry().ollama_tools(),
    )
    assert len(reply.tool_calls) == 1
    assert reply.tool_calls[0].name == "get_memory"
    assert attempted_remote == []


def test_readiness_wait_retries_with_backoff_and_raises_clean_error() -> None:
    attempts = {"n": 0}

    def flaky_handler(request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise httpx.ConnectError("connection refused")
        return httpx.Response(200, json={"models": [{"name": "qwen3:4b"}]})

    client = OllamaClient(
        transport=httpx.MockTransport(flaky_handler),
        readiness_retries=4,
        readiness_backoff_seconds=0.001,
    )
    data = client.wait_until_ready()
    assert attempts["n"] == 3
    assert data["models"][0]["name"] == "qwen3:4b"

    def always_down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    down_client = OllamaClient(
        transport=httpx.MockTransport(always_down),
        readiness_retries=2,
        readiness_backoff_seconds=0.001,
    )
    with pytest.raises(OllamaUnavailableError, match="ollama serve"):
        down_client.wait_until_ready()


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("<think>internal reasoning</think>\n\nYou have 16 GB RAM.", "You have 16 GB RAM."),
        ("Hmm let me think...\n</think>\n\nYou have 16 GB RAM.", "You have 16 GB RAM."),
        ("Answer text <think>unfinished reasoning", "Answer text"),
        ("Plain clean answer.", "Plain clean answer."),
        ("", ""),
    ],
)
def test_strip_thinking_text_removes_all_thinking_patterns(raw: str, expected: str) -> None:
    assert strip_thinking_text(raw) == expected


def test_ollama_chat_strips_thinking_and_parses_string_tool_args() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "model": "qwen3:4b",
                "message": {
                    "role": "assistant",
                    "thinking": "secret chain of thought",
                    "content": "reasoning...\n</think>\n\nCalling PCI tool.",
                    "tool_calls": [
                        {
                            "function": {
                                "name": "get_pci_usb_devices",
                                "arguments": '{"bus": "usb"}',
                            }
                        }
                    ],
                },
            },
        )

    client = OllamaClient(transport=httpx.MockTransport(handler))
    reply = client.chat([{"role": "user", "content": "List USB devices"}])
    assert reply.content == "Calling PCI tool."
    assert reply.thinking == "secret chain of thought"
    assert reply.tool_calls[0].name == "get_pci_usb_devices"
    assert reply.tool_calls[0].arguments == {"bus": "usb"}


def test_ollama_chat_detects_truncated_untagged_thinking_when_done_reason_is_length() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "model": "qwen3:4b",
                "done_reason": "length",
                "message": {
                    "role": "assistant",
                    "content": "Okay, let's see. The user is asking about RAM slots and I called get_memory...",
                },
            },
        )

    client = OllamaClient(think=False, transport=httpx.MockTransport(handler))
    reply = client.chat([{"role": "user", "content": "How many slots are free?"}])
    assert reply.truncated_thinking is True
    assert reply.content == ""
    assert reply.thinking is not None and "Okay, let's see" in reply.thinking


@pytest.mark.live
def test_live_ollama_qwen3_4b_tool_calling_smoke() -> None:
    """Live smoke test (run via `make test-live`) verifying real local tool calls."""
    registry = build_default_registry()
    client = OllamaClient(model="qwen3:4b", temperature=0.0, think=False)
    client.wait_until_ready()
    reply = client.chat(
        [
            {"role": "user", "content": "How much RAM do I have?"},
        ],
        tools=registry.ollama_tools(),
    )
    assert any(tc.name == "get_memory" for tc in reply.tool_calls)
