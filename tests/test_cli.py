"""CLI tests for `ask`, `chat` slash commands, `--show-prompt`, `--log`, `--dmidecode-file`, and `doctor`."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

import hwassistant.cli as cli_mod
from hwassistant.llm.base import LLMClient, LLMReply, ToolCallRequest

runner = CliRunner()
FIXTURES_ROOT = Path(__file__).resolve().parent / "fixtures"


class _FakeLLM(LLMClient):
    def __init__(self, replies: list[LLMReply]) -> None:
        self._replies = list(replies)

    def chat(self, messages, tools=None) -> LLMReply:
        if not self._replies:
            return LLMReply(content="You have 16 GB RAM installed.")
        return self._replies.pop(0)


def test_cli_ask_with_scenario_show_prompt_and_opt_in_log(
    monkeypatch,
    tmp_path: Path,
) -> None:
    fake = _FakeLLM(
        [
            LLMReply(tool_calls=[ToolCallRequest(name="get_memory", arguments={})]),
            LLMReply(
                content="You have 16 GB RAM in 1 of 2 slots. Board max is 64 GB (low confidence)."
            ),
        ]
    )
    monkeypatch.setattr(cli_mod, "build_llm_client", lambda **kw: fake)

    log_file = tmp_path / "session.jsonl"
    result = runner.invoke(
        cli_mod.app,
        [
            "ask",
            "How much RAM do I have?",
            "--scenario",
            "laptop_2slots_1populated",
            "--show-prompt",
            "--log",
            str(log_file),
            "--no-stream",
        ],
    )
    assert result.exit_code == 0, result.output
    assert "Prompt sent to model" in result.output
    assert "16 GB" in result.output
    assert log_file.is_file()
    logged = json.loads(log_file.read_text(encoding="utf-8").splitlines()[0])
    assert logged["tools"] == ["get_memory"]


def test_cli_chat_slash_commands_and_redacted_export(
    monkeypatch,
    tmp_path: Path,
) -> None:
    fake = _FakeLLM(
        [
            LLMReply(tool_calls=[ToolCallRequest(name="get_network", arguments={})]),
            LLMReply(
                content=(
                    "Detected wlan0 (wireless) and enp3s0 (wired). "
                    "Leak test aa:bb:cc:dd:ee:ff and 192.168.1.55"
                )
            ),
        ]
    )
    monkeypatch.setattr(cli_mod, "build_llm_client", lambda **kw: fake)

    export_file = tmp_path / "exported.md"
    stdin_script = "\n".join(
        [
            "/tools",
            "What network interfaces do I have?",
            f"/export {export_file}",
            "/clear",
            "/quit",
        ]
    ) + "\n"

    result = runner.invoke(
        cli_mod.app,
        ["chat", "--scenario", "laptop_2slots_1populated", "--no-stream"],
        input=stdin_script,
    )
    assert result.exit_code == 0, result.output
    assert "Registered Hardware Tools" in result.output
    assert "Exported REDACTED transcript" in result.output
    assert "cleared" in result.output.lower()
    assert export_file.is_file()

    exported = export_file.read_text(encoding="utf-8")
    assert "aa:bb:cc:dd:ee:ff" not in exported
    assert "192.168.1.55" not in exported
    assert "[REDACTED-MAC]" in exported
    assert "[REDACTED-IP]" in exported


def test_cli_ask_with_dmidecode_snapshot_flag(monkeypatch, tmp_path: Path) -> None:
    snap = tmp_path / "dmi.txt"
    snap.write_text(
        (
            FIXTURES_ROOT
            / "laptop_2slots_1populated"
            / "commands"
            / "dmidecode_memory_sudo.stdout"
        ).read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    fake = _FakeLLM(
        [
            LLMReply(tool_calls=[ToolCallRequest(name="get_memory", arguments={})]),
            LLMReply(
                content="You have 16 GB in 1 of 2 slots, board max 64 GB (low confidence)."
            ),
        ]
    )
    monkeypatch.setattr(cli_mod, "build_llm_client", lambda **kw: fake)

    result = runner.invoke(
        cli_mod.app,
        [
            "ask",
            "Can I add more RAM?",
            "--scenario",
            "permission_denied_dmidecode",
            "--dmidecode-file",
            str(snap),
            "--no-stream",
        ],
    )
    assert result.exit_code == 0, result.output
    assert "16 GB" in result.output


def test_cli_doctor_on_permission_denied_and_missing_lscpu_fixtures() -> None:
    r1 = runner.invoke(
        cli_mod.app,
        ["doctor", "--scenario", "permission_denied_dmidecode", "--no-ollama", "--json"],
    )
    assert r1.exit_code == 0, r1.output
    data1 = json.loads(r1.output)
    assert data1["root_data"]["status"] == "permission_denied"
    assert data1["loopback"]["is_loopback"] is True
    assert any("visudo" in s for s in data1["next_steps"])

    r2 = runner.invoke(
        cli_mod.app,
        ["doctor", "--scenario", "missing_lscpu", "--no-ollama", "--json"],
    )
    assert r2.exit_code == 0, r2.output
    data2 = json.loads(r2.output)
    lscpu_entry = next(t for t in data2["tools"] if t["binary"] == "lscpu")
    assert lscpu_entry["available"] is False


def test_cli_blocks_remote_ollama_host_without_flag(monkeypatch) -> None:
    monkeypatch.setenv("OLLAMA_HOST", "http://192.168.1.99:11434")
    result = runner.invoke(
        cli_mod.app,
        ["ask", "How much RAM do I have?", "--scenario", "laptop_2slots_1populated"],
    )
    assert result.exit_code == 1
    assert "Refusing non-loopback" in result.output
