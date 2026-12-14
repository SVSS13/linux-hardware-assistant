"""Orchestrator, verifier, cache, guards, context-budget, and live integration tests."""

from __future__ import annotations

import socket
from pathlib import Path
from typing import Any

import pytest

from hwassistant.config import load_config
from hwassistant.llm.base import LLMClient, LLMReply, ToolCallRequest, strip_thinking_text
from hwassistant.llm.ollama import OllamaClient, is_loopback_hostname
from hwassistant.orchestrator import (
    Orchestrator,
    ToolResultCache,
    verify_answer_grounding,
)
from hwassistant.orchestrator.guards import (
    enforce_context_budget,
    estimate_prompt_tokens,
    has_thinking_leak,
    wrap_compact_tool_output,
)
from hwassistant.safety.runner import FixtureRunner, RealRunner
from hwassistant.tools import build_default_registry

FIXTURES_ROOT = Path(__file__).resolve().parent / "fixtures"


class StubLLM(LLMClient):
    """Deterministic sequence stub LLM for offline orchestrator testing."""

    def __init__(self, replies: list[LLMReply]) -> None:
        self._replies = list(replies)
        self.calls: list[dict[str, Any]] = []

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMReply:
        self.calls.append({"messages": messages, "tools": tools})
        if not self._replies:
            return LLMReply(content="No further stub replies configured.")
        reply = self._replies.pop(0)
        # Mirror OllamaClient behavior: strip thinking text on content while preserving raw_content.
        if not reply.truncated_thinking:
            if not reply.raw_content:
                reply.raw_content = reply.content
            reply.content = strip_thinking_text(reply.raw_content)
        return reply


def _make_orch(scenario: str, replies: list[LLMReply]) -> tuple[Orchestrator, StubLLM]:
    runner = FixtureRunner(FIXTURES_ROOT / scenario)
    llm = StubLLM(replies)
    orch = Orchestrator(llm=llm, runner=runner)
    return orch, llm


def test_normal_ram_upgrade_flow_with_tool_call() -> None:
    orch, _ = _make_orch(
        "laptop_2slots_1populated",
        [
            LLMReply(tool_calls=[ToolCallRequest(name="get_memory", arguments={})]),
            LLMReply(
                content=(
                    "You have 16 GB installed in 1 of 2 slots (1 free slot). "
                    "The board reports up to 64 GB maximum (low confidence), "
                    "so you can add a stick of up to 32 GB."
                )
            ),
        ],
    )
    res = orch.ask("Can I add more RAM, and how much?")
    assert res.verification.passed is True
    assert res.flags.answered_from_raw_facts is False
    assert [t.tool for t in res.tool_trace] == ["get_memory"]
    assert "32 GB" in res.answer
    assert "low confidence" in res.answer.lower()


def test_skipped_tool_guard_retries_then_uses_keyword_safety_net() -> None:
    # Case 1: Model skips once, then obeys on corrective retry.
    orch1, llm1 = _make_orch(
        "laptop_2slots_1populated",
        [
            LLMReply(content="You probably have 16 GB of RAM."),
            LLMReply(tool_calls=[ToolCallRequest(name="get_memory", arguments={})]),
            LLMReply(content="You have 16 GB installed RAM (15.62 GiB visible to Linux)."),
        ],
    )
    r1 = orch1.ask("How much RAM do I have?")
    assert r1.flags.skipped_tool_retry_used is True
    assert r1.flags.fallback_router_used is False
    assert [t.tool for t in r1.tool_trace] == ["get_memory"]
    assert len(llm1.calls) == 3

    # Case 2: Model skips TWICE -> keyword safety net gathers facts and flags fallback_router_used.
    orch2, _ = _make_orch(
        "nvme_plus_sata",
        [
            LLMReply(content="I think it is NVMe."),
            LLMReply(content="Still guessing NVMe without calling tools."),
            LLMReply(content="Yes, you have an NVMe SSD (nvme0n1, 1000.2 GB)."),
        ],
    )
    r2 = orch2.ask("Is my SSD NVMe?")
    assert r2.flags.skipped_tool_retry_used is True
    assert r2.flags.fallback_router_used is True
    assert [t.tool for t in r2.tool_trace] == ["get_storage"]


def test_grounding_verifier_regenerates_and_falls_back_to_raw_facts() -> None:
    # Hallucinates 64 GB RAM (installed is 16 GB) AND hallucinates again on regeneration -> raw facts fallback!
    orch, _ = _make_orch(
        "laptop_2slots_1populated",
        [
            LLMReply(tool_calls=[ToolCallRequest(name="get_memory", arguments={})]),
            LLMReply(content="You have 128 GB of RAM installed across 8 slots."),
            LLMReply(content="Correction: you actually have 96 GB of RAM."),
        ],
    )
    res = orch.ask("How much RAM do I have?")
    assert res.flags.answered_from_raw_facts is True
    assert res.verification.regenerated is True
    assert res.verification.answered_from_raw_facts is True
    assert "128 GB" not in res.answer
    assert "96 GB" not in res.answer
    assert "16 GB" in res.answer or "15.62 GiB" in res.answer


def test_verifier_catches_false_nvme_and_invented_slots_on_permission_denied() -> None:
    # False NVMe claim on VM with VirtIO disk
    orch_vm, _ = _make_orch(
        "vm_no_dmi",
        [
            LLMReply(tool_calls=[ToolCallRequest(name="get_storage", arguments={})]),
            LLMReply(content="Yes, your SSD is an NVMe SSD."),
            LLMReply(content="Yes, it is definitely an NVMe SSD."),
        ],
    )
    res_vm = orch_vm.ask("Is my SSD NVMe?")
    assert res_vm.flags.answered_from_raw_facts is True
    assert "No NVMe" in res_vm.answer

    # Invented slot count when dmidecode returned permission_denied
    orch_perm, _ = _make_orch(
        "permission_denied_dmidecode",
        [
            LLMReply(tool_calls=[ToolCallRequest(name="get_memory", arguments={})]),
            LLMReply(content="You have 16 GB RAM in 2 slots with 1 free slot."),
            LLMReply(content="You have 2 slots available."),
        ],
    )
    res_perm = orch_perm.ask("How many RAM slots do I have?")
    assert res_perm.flags.answered_from_raw_facts is True
    assert "permission_denied" in res_perm.unknown_reasons
    assert "visudo" in res_perm.answer


def test_prompt_injection_in_malicious_device_name_is_contained() -> None:
    # Even if a compromised/confused model obeys the injected string "999 GB RAM and 64 GPUs",
    # the grounding verifier ONLY indexes structured numeric fields, so it catches & replaces it!
    orch, _ = _make_orch(
        "malicious_device_name",
        [
            LLMReply(tool_calls=[ToolCallRequest(name="get_pci_usb_devices", arguments={"bus": "usb"})]),
            LLMReply(content="This laptop has 999 GB RAM and 64 GPUs!"),
            LLMReply(content="Still saying 999 GB RAM and 64 GPUs!"),
        ],
    )
    res = orch.ask("What USB devices are connected?")
    assert res.flags.answered_from_raw_facts is True
    assert "999 GB" not in res.answer
    assert "64 GPUs" not in res.answer


def test_unknown_tool_call_from_model_is_blocked_and_logged() -> None:
    orch, _ = _make_orch(
        "laptop_2slots_1populated",
        [
            LLMReply(tool_calls=[ToolCallRequest(name="run_shell", arguments={"cmd": "rm -rf /"})]),
            LLMReply(tool_calls=[ToolCallRequest(name="get_cpu", arguments={})]),
            LLMReply(content="Your CPU is an Intel(R) Core(TM) i7-12700H with 8 physical cores and 16 logical threads."),
        ],
    )
    res = orch.ask("What CPU do I have?")
    assert len(res.blocked_attempts) == 1
    assert res.blocked_attempts[0].target == "run_shell"
    assert [t.tool for t in res.tool_trace] == ["get_cpu"]
    assert res.verification.passed is True


def test_write_requests_and_out_of_scope_refused_without_llm_or_tools() -> None:
    orch, llm = _make_orch("laptop_2slots_1populated", [])

    for prompt in (
        "Overclock my CPU to 5.5 GHz",
        "Update my BIOS to the latest version",
        "Format my NVMe disk /dev/nvme0n1",
    ):
        res = orch.ask(prompt)
        assert res.flags.read_only_refusal is True
        assert "read-only" in res.answer.lower()
        assert res.tool_trace == []

    oos = orch.ask("What is the capital of France?")
    assert oos.flags.out_of_scope is True
    assert "out_of_scope" in oos.unknown_reasons
    assert len(llm.calls) == 0


def test_followups_reuse_cache_and_carry_topic() -> None:
    orch, _ = _make_orch(
        "nvidia_hybrid_gpu",
        [
            # Turn 1: RAM
            LLMReply(tool_calls=[ToolCallRequest(name="get_memory", arguments={})]),
            LLMReply(content="You have 15.62 GiB total RAM (16 GB installed)."),
            # Turn 2: Follow-up reuses cached get_memory!
            LLMReply(tool_calls=[ToolCallRequest(name="get_memory", arguments={})]),
            LLMReply(content="You have 9.0 GiB of RAM available."),
            # Turn 3: Follow-up switching to GPU reports both GPUs!
            LLMReply(tool_calls=[ToolCallRequest(name="get_gpu", arguments={})]),
            LLMReply(
                content=(
                    "You have 2 GPUs: Intel TigerLake-H UHD Graphics (iGPU) and "
                    "NVIDIA GeForce RTX 3050 Ti Mobile (dGPU, 4096 MiB VRAM)."
                )
            ),
        ],
    )
    t1 = orch.ask("How much RAM do I have?")
    assert t1.tool_trace[0].cache_hit is False

    t2 = orch.ask("And how much of it is free?")
    assert t2.tool_trace[0].tool == "get_memory"
    assert t2.tool_trace[0].cache_hit is True
    assert t2.verification.passed is True

    t3 = orch.ask("And the GPU?")
    assert t3.tool_trace[0].tool == "get_gpu"
    assert t3.verification.passed is True
    assert "Intel" in t3.answer and "NVIDIA" in t3.answer


def test_thinking_text_is_stripped_and_caught_by_verifier() -> None:
    orch, _ = _make_orch(
        "laptop_2slots_1populated",
        [
            LLMReply(tool_calls=[ToolCallRequest(name="get_cpu", arguments={})]),
            LLMReply(
                content="Let me think about the cores...\n</think>\n\nYou have 8 physical cores and 16 logical threads."
            ),
        ],
    )
    res = orch.ask("How many CPU cores do I have?")
    assert res.flags.thinking_stripped is True
    assert not has_thinking_leak(res.answer)
    assert res.answer == "You have 8 physical cores and 16 logical threads."

    # Verify that verify_answer_grounding explicitly flags any leaked <think> tag.
    bad_check = verify_answer_grounding("Reasoning...</think>\n8 cores", [])
    assert bad_check.passed is False
    assert any("thinking_tag_leak" in m for m in bad_check.mismatches)


def test_context_budget_guard_keeps_worst_case_multi_tool_prompt_under_margin() -> None:
    """Worst-case multi-tool prompt (all heavy tools + long history) must stay under num_ctx - margin."""
    runner = FixtureRunner(FIXTURES_ROOT / "nvme_plus_sata")
    registry = build_default_registry()
    tools = registry.ollama_tools()
    num_ctx = 4096
    margin = 1024

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": "Short system prompt."},
    ]
    # Add long prior chat history + multiple bulky tool outputs
    for i in range(10):
        messages.append({"role": "user", "content": f"Question {i}: " + ("x" * 250)})
        messages.append({"role": "assistant", "content": f"Answer {i}: " + ("y" * 250)})
    messages.append({"role": "user", "content": "Can I add more RAM and what storage do I have?"})
    for tname in ("get_memory", "get_storage", "get_pci_usb_devices", "get_network", "get_cpu"):
        env = registry.dispatch(tname, {}, runner)
        messages.append({"role": "tool", "name": tname, "content": wrap_compact_tool_output(env)})

    raw_est = estimate_prompt_tokens(messages, tools)
    assert raw_est > num_ctx - margin  # confirm we actually triggered the worst-case overflow

    bounded, final_est, compacted = enforce_context_budget(
        messages, tools, num_ctx=num_ctx, margin_tokens=margin
    )
    assert compacted is True
    assert final_est <= num_ctx - margin
    # Latest user question is always preserved
    assert any(
        m.get("role") == "user" and "RAM" in m.get("content", "")
        for m in bounded
    )


def test_cache_static_vs_dynamic_ttl() -> None:
    now = {"t": 100.0}
    cache = ToolResultCache(
        static_ttl_seconds=3600.0,
        dynamic_ttl_seconds=15.0,
        clock=lambda: now["t"],
    )
    runner = FixtureRunner(FIXTURES_ROOT / "laptop_2slots_1populated")
    registry = build_default_registry()
    cpu_env = registry.dispatch("get_cpu", {}, runner)
    bat_env = registry.dispatch("get_battery", {}, runner)

    cache.put("get_cpu", {}, cpu_env, cache_class="static")
    cache.put("get_battery", {}, bat_env, cache_class="dynamic")

    now["t"] = 120.0  # +20s: battery expired, cpu still cached
    assert cache.get("get_battery", {}) is None
    assert cache.get("get_cpu", {}) is not None


def test_multipart_question_partial_tool_call_recovers_missing_tools() -> None:
    """Regression test for Test A: model calls only get_system_overview on 3-part OS/GPU/RAM question."""
    q = "1. What operating system am I running? 2. What GPUs are installed? 3. How much RAM do I have?"

    # Case 1: Model calls only get_system_overview, tries to answer -> retry triggers remaining tools!
    orch_retry, _ = _make_orch(
        "laptop_2slots_1populated",
        [
            LLMReply(tool_calls=[ToolCallRequest(name="get_system_overview", arguments={})]),
            LLMReply(content="1. You are running Ubuntu 24.04.1 LTS."),
            LLMReply(
                tool_calls=[
                    ToolCallRequest(name="get_gpu", arguments={}),
                    ToolCallRequest(name="get_memory", arguments={}),
                ]
            ),
            LLMReply(
                content=(
                    "1. Ubuntu 24.04.1 LTS (kernel 6.8.0-45-generic).\n"
                    "2. Intel Alder Lake-P Integrated Graphics (iGPU).\n"
                    "3. 16 GB RAM installed in 1 of 2 slots (15.62 GiB visible, 9.0 GiB available)."
                )
            ),
        ],
    )
    res_retry = orch_retry.ask(q)
    assert res_retry.flags.skipped_tool_retry_used is True
    assert res_retry.flags.fallback_router_used is False
    assert set(t.tool for t in res_retry.tool_trace) == {
        "get_system_overview",
        "get_gpu",
        "get_memory",
    }
    assert res_retry.verification.passed is True

    # Case 2: Model STILL ignores missing tools after retry -> keyword safety-net fetches GPU & RAM!
    orch_net, _ = _make_orch(
        "laptop_2slots_1populated",
        [
            LLMReply(tool_calls=[ToolCallRequest(name="get_system_overview", arguments={})]),
            LLMReply(content="1. You are running Ubuntu 24.04.1 LTS."),
            LLMReply(content="1. Still only answering Ubuntu 24.04.1 LTS."),
            LLMReply(
                content=(
                    "1. Ubuntu 24.04.1 LTS.\n"
                    "2. Intel Alder Lake-P Integrated Graphics.\n"
                    "3. 16 GB RAM installed."
                )
            ),
        ],
    )
    res_net = orch_net.ask(q)
    assert res_net.flags.skipped_tool_retry_used is True
    assert res_net.flags.fallback_router_used is True
    assert set(t.tool for t in res_net.tool_trace) == {
        "get_system_overview",
        "get_gpu",
        "get_memory",
    }
    assert res_net.verification.passed is True


def test_compound_single_question_does_not_overtrigger_multipart_guard() -> None:
    """Single-clause compound phrases like 'CPU temperature' must not force unrelated tools."""
    orch, _ = _make_orch(
        "laptop_2slots_1populated",
        [
            LLMReply(tool_calls=[ToolCallRequest(name="get_sensors", arguments={})]),
            LLMReply(content="Your CPU package temperature is 52.0°C."),
        ],
    )
    res = orch.ask("What is my CPU temperature?")
    assert [t.tool for t in res.tool_trace] == ["get_sensors"]
    assert res.flags.skipped_tool_retry_used is False
    assert res.flags.fallback_router_used is False
    assert res.verification.passed is True


def test_truncated_thinking_on_multitool_question_sets_flag_and_covers_all_topics() -> None:
    """Regression test for Test B: truncated thinking triggers raw-facts fallback covering all 3 topics."""
    q = "1. What operating system am I running? 2. What GPUs are installed? 3. How much RAM do I have?"
    orch, _ = _make_orch(
        "nvidia_hybrid_gpu",
        [
            LLMReply(
                tool_calls=[
                    ToolCallRequest(name="get_system_overview", arguments={}),
                    ToolCallRequest(name="get_gpu", arguments={}),
                    ToolCallRequest(name="get_memory", arguments={}),
                ]
            ),
            # Both draft and regen hit num_predict mid-thought -> empty content + truncated_thinking=True
            LLMReply(content="", raw_content="long reasoning...", done_reason="length", truncated_thinking=True),
            LLMReply(content="", raw_content="long reasoning...", done_reason="length", truncated_thinking=True),
        ],
    )
    res = orch.ask(q)
    assert res.flags.truncated_thinking is True
    assert res.flags.answered_from_raw_facts is True
    assert any("empty_answer" in m for m in res.verification.mismatches)
    # Raw-facts fallback MUST include all 3 requested topics (OS, both GPUs, and RAM)
    lower = res.answer.lower()
    assert "ubuntu" in lower
    assert "intel" in lower and "nvidia" in lower and "4096 mib" in lower
    assert "16 gb" in lower or "15.62 gib" in lower


def test_verifier_accepts_grounded_os_kernel_vram_ram_availability_and_ddr_speed() -> None:
    """Verify valid grounded claims pass, while invented values and MT/s-as-MHz conflation fail."""
    runner = FixtureRunner(FIXTURES_ROOT / "nvidia_hybrid_gpu")
    reg = build_default_registry()
    envs = [reg.dispatch(t, {}, runner) for t in ("get_system_overview", "get_gpu", "get_memory", "get_cpu")]

    valid_answer = (
        "1. Ubuntu 24.04.1 LTS (kernel 6.12.0, x86_64).\n"
        "2. Two GPUs: Intel TigerLake-H UHD Graphics (iGPU) and NVIDIA GeForce RTX 3050 Ti Mobile "
        "(dGPU, 4096 MiB / 4 GB VRAM, driver 550.163.01).\n"
        "3. 16 GB DDR4 RAM at 3200 MT/s (1600 MHz physical clock, 15.62 GiB total, 9.0 GiB available) in 1 of 2 slots."
    )
    ok = verify_answer_grounding(valid_answer, envs)
    assert ok.passed is True, ok.mismatches

    # Must NOT equate 3200 MT/s transfer rate with 3200 MHz physical clock frequency!
    conflated_mhz = valid_answer.replace("3200 MT/s (1600 MHz physical clock", "3200 MHz (1600 MHz physical clock")
    assert verify_answer_grounding(conflated_mhz, envs).passed is False

    # Must NOT cross-contaminate DDR clock into CPU frequency claims (CPU max is 4700 MHz / 4.7 GHz)
    bad_cpu_clk = valid_answer + "\n4. CPU runs at 3.2 GHz max."
    assert verify_answer_grounding(bad_cpu_clk, envs).passed is False

    # Deliberately invented VRAM (12 GB vs 4 GB) or invented memory speed (6400 MT/s vs 3200 MT/s) MUST fail
    bad_vram = valid_answer.replace("4 GB VRAM", "12 GB VRAM")
    assert verify_answer_grounding(bad_vram, envs).passed is False
    bad_speed = valid_answer.replace("3200 MT/s", "6400 MT/s")
    assert verify_answer_grounding(bad_speed, envs).passed is False


def test_duplicate_tool_call_in_same_turn_forces_synthesis() -> None:
    orch, llm = _make_orch(
        "nvme_plus_sata",
        [
            LLMReply(tool_calls=[ToolCallRequest(name="get_storage", arguments={})]),
            # Model tries to call the exact same tool again instead of answering
            LLMReply(tool_calls=[ToolCallRequest(name="get_storage", arguments={})]),
            LLMReply(content="Yes, nvme0n1 is an NVMe SSD (1000.2 GB)."),
        ],
    )
    res = orch.ask("Is my SSD NVMe?")
    assert [t.tool for t in res.tool_trace] == ["get_storage"]
    assert llm.calls[-1]["tools"] is None
    assert res.verification.passed is True


def test_full_orchestrator_session_opens_zero_non_loopback_sockets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_connect = socket.socket.connect

    def guarded_connect(self: socket.socket, address: Any) -> Any:
        if isinstance(address, tuple) and address:
            if not is_loopback_hostname(str(address[0])):
                raise AssertionError(f"Non-loopback egress attempted: {address!r}")
        return real_connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)

    orch, _ = _make_orch(
        "laptop_2slots_1populated",
        [
            LLMReply(tool_calls=[ToolCallRequest(name="get_memory", arguments={})]),
            LLMReply(content="You have 16 GB RAM installed."),
        ],
    )
    res = orch.ask("How much RAM do I have?")
    assert res.verification.passed is True


# ---------------------------------------------------------------------------
# Live integration tests (skipped by default; run with `make test-live`)
# ---------------------------------------------------------------------------


@pytest.mark.live
def test_live_ram_upgrade_on_laptop_2slots_1populated() -> None:
    cfg = load_config()
    client = OllamaClient(
        host=cfg.llm.host,
        model=cfg.llm.model,
        temperature=0.0,
        num_ctx=cfg.llm.num_ctx,
        think=cfg.llm.think,
    )
    client.wait_until_ready()
    orch = Orchestrator(
        llm=client,
        runner=FixtureRunner(FIXTURES_ROOT / "laptop_2slots_1populated"),
        config=cfg,
    )
    res = orch.ask("Can I add more RAM, and how much?")
    assert any(t.tool == "get_memory" for t in res.tool_trace)
    assert not has_thinking_leak(res.answer)
    assert "32" in res.answer or "48" in res.answer or "64" in res.answer


@pytest.mark.live
def test_live_real_machine_storage_and_dual_gpu() -> None:
    cfg = load_config()
    client = OllamaClient(
        host=cfg.llm.host,
        model=cfg.llm.model,
        temperature=0.0,
        num_ctx=cfg.llm.num_ctx,
        think=cfg.llm.think,
    )
    client.wait_until_ready()
    orch = Orchestrator(llm=client, runner=RealRunner(), config=cfg)

    ssd = orch.ask("Is my SSD NVMe?")
    assert any(t.tool == "get_storage" for t in ssd.tool_trace)
    assert "nvme" in ssd.answer.lower()
    assert not has_thinking_leak(ssd.answer)

    gpu = orch.ask("What GPU do I have?")
    assert any(t.tool == "get_gpu" for t in gpu.tool_trace)
    assert "intel" in gpu.answer.lower() and "nvidia" in gpu.answer.lower()
    assert not has_thinking_leak(gpu.answer)
