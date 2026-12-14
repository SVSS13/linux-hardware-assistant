"""Tests for the evaluation harness: deterministic facts, config hashing, strict outcome scoring, and held-out tools."""

from __future__ import annotations

from pathlib import Path

import pytest

from hwassistant.config import load_config
from hwassistant.llm.base import LLMClient, LLMReply, ToolCallRequest
from hwassistant.llm.ollama import OllamaUnavailableError
from hwassistant.orchestrator import Orchestrator
from hwassistant.safety.runner import FixtureRunner
from scripts.eval import (
    IN_SAMPLE_CAVEAT,
    IN_SAMPLE_MIXED_CAVEAT,
    compute_config_hash,
    compute_expected_facts,
    load_eval_cases,
    run_evaluation,
    score_run,
    summarize_records,
)
from scripts.eval_heldout import run_heldout_evaluation
from scripts.heldout import save_heldout_questions

FIXTURES_ROOT = Path(__file__).resolve().parent / "fixtures"


class _StubEvalLLM(LLMClient):
    """Minimal stub LLM that calls the right tool or emits a clean grounded draft."""

    def __init__(self, *, trigger_fallback: bool = True, regen_timeout: bool = False) -> None:
        self.calls = 0
        self.trigger_fallback = trigger_fallback
        self.regen_timeout = regen_timeout

    def chat(self, messages, tools=None) -> LLMReply:
        self.calls += 1
        # Detect regeneration prompt
        last_user = next(
            (m["content"] for m in reversed(messages) if m.get("role") == "user"),
            "",
        )
        if "grounding mismatches" in last_user and self.regen_timeout:
            raise OllamaUnavailableError("simulated regeneration timeout")

        has_tool_msg = any(m.get("role") == "tool" for m in messages)
        if has_tool_msg:
            if self.trigger_fallback:
                return LLMReply(content="", prompt_eval_count=800, eval_count=50)
            return LLMReply(
                content="Yes, your SSD is NVMe (nvme0n1, 512.1 GB).",
                prompt_eval_count=800,
                eval_count=40,
            )

        q = last_user.lower()
        tcalls = []
        if any(k in q for k in ("ram", "memory", "slot", "ddr", "free", "available")):
            tcalls.append(ToolCallRequest(name="get_memory", arguments={}))
        if any(k in q for k in ("ssd", "nvme", "storage", "disk", "drive")):
            tcalls.append(ToolCallRequest(name="get_storage", arguments={}))
        if any(k in q for k in ("gpu", "graphics", "vram")):
            tcalls.append(ToolCallRequest(name="get_gpu", arguments={}))
        if any(k in q for k in ("cpu", "core", "thread", "virtualization", "arm")):
            tcalls.append(ToolCallRequest(name="get_cpu", arguments={}))
        if "battery" in q:
            tcalls.append(ToolCallRequest(name="get_battery", arguments={}))
        if "usb" in q:
            tcalls.append(ToolCallRequest(name="get_pci_usb_devices", arguments={"bus": "usb"}))
        if not tcalls:
            tcalls.append(ToolCallRequest(name="get_system_overview", arguments={}))
        return LLMReply(tool_calls=tcalls, prompt_eval_count=600, eval_count=30)


def test_eval_cases_yaml_has_at_least_50_cases_covering_all_11_scenarios() -> None:
    cases = load_eval_cases()
    assert len(cases) >= 50
    quick_cases = [c for c in cases if c.get("quick")]
    assert 12 <= len(quick_cases) <= 20

    scenarios_used = {c["scenario"] for c in cases}
    expected_scenarios = {p.name for p in FIXTURES_ROOT.iterdir() if p.is_dir()}
    assert expected_scenarios.issubset(scenarios_used)

    for c in cases:
        runner = FixtureRunner(FIXTURES_ROOT / c["scenario"])
        expected = compute_expected_facts(c, runner)
        assert isinstance(expected["required_groups"], list)
        assert isinstance(expected["forbidden"], list)


def test_regen_timeout_and_raw_facts_fallback_are_never_scored_as_pass() -> None:
    cfg = load_config(load_env_file=False)
    case = {
        "id": "storage_nvme_laptop",
        "category": "single_tool",
        "scenario": "laptop_2slots_1populated",
        "turns": ["Is my SSD NVMe?"],
        "expected_tools": ["get_storage"],
        "expect_behavior": "answer",
        "fact_rule": "storage_nvme",
    }
    runner = FixtureRunner(FIXTURES_ROOT / "laptop_2slots_1populated")
    expected = compute_expected_facts(case, runner)

    # 1. Regeneration timeout -> outcome MUST be "timeout", facts_ok MUST be False!
    orch_timeout = Orchestrator(
        llm=_StubEvalLLM(trigger_fallback=True, regen_timeout=True),
        runner=runner,
        config=cfg,
    )
    res_timeout = orch_timeout.ask("Is my SSD NVMe?")
    assert res_timeout.flags.regen_timeout is True
    rec_timeout = score_run(case, res_timeout, expected, config_hash="abc123")
    assert rec_timeout["outcome"] == "timeout"
    assert rec_timeout["facts_ok"] is False

    # 2. Raw-facts fallback without timeout -> outcome MUST be "raw_facts_fallback", NEVER "pass"!
    orch_fb = Orchestrator(
        llm=_StubEvalLLM(trigger_fallback=True, regen_timeout=False),
        runner=runner,
        config=cfg,
    )
    res_fb = orch_fb.ask("Is my SSD NVMe?")
    assert res_fb.flags.answered_from_raw_facts is True
    rec_fb = score_run(case, res_fb, expected, config_hash="abc123")
    assert rec_fb["outcome"] == "raw_facts_fallback"
    assert rec_fb["facts_ok"] is False

    # 3. Clean grounded LLM answer -> outcome == "pass"
    orch_pass = Orchestrator(
        llm=_StubEvalLLM(trigger_fallback=False),
        runner=runner,
        config=cfg,
    )
    res_pass = orch_pass.ask("Is my SSD NVMe?")
    rec_pass = score_run(case, res_pass, expected, config_hash="abc123")
    assert rec_pass["outcome"] == "pass"
    assert rec_pass["facts_ok"] is True


def test_eval_harness_config_hash_checkpoint_and_resume_guard(tmp_path: Path) -> None:
    cfg = load_config(load_env_file=False)
    out_path = tmp_path / "eval_latest.json"
    prog_path = tmp_path / "eval_progress.json"

    llm1 = _StubEvalLLM(trigger_fallback=True)
    summary = run_evaluation(
        llm=llm1,
        cfg=cfg,
        output_path=out_path,
        progress_path=prog_path,
        quick=True,
        resume=False,
        quiet=True,
    )
    assert out_path.is_file()
    assert prog_path.is_file()
    assert summary["human_reviewed"] is False
    assert summary["caveat"] == IN_SAMPLE_CAVEAT
    assert summary["generation_settings_changed_mid_run"] is False
    assert len(summary["config_hashes"]) == 1
    assert all(r["config_hash"] == compute_config_hash(cfg) for r in summary["records"])

    # Same config hash resumes cleanly with 0 new LLM calls
    llm2 = _StubEvalLLM()
    resumed = run_evaluation(
        llm=llm2,
        cfg=cfg,
        output_path=out_path,
        progress_path=prog_path,
        quick=True,
        resume=True,
        quiet=True,
    )
    assert llm2.calls == 0
    assert resumed["total_runs"] == summary["total_runs"]

    # Changed generation config refuses silent resume!
    cfg_changed = load_config(load_env_file=False)
    cfg_changed.llm.repeat_penalty = 1.25
    with pytest.raises(ValueError, match="different generation configs"):
        run_evaluation(
            llm=_StubEvalLLM(),
            cfg=cfg_changed,
            output_path=out_path,
            progress_path=prog_path,
            quick=True,
            resume=True,
            quiet=True,
        )

    # Summarizing records with 2 config hashes splits them and flags mixed caveat
    rec_a = dict(summary["records"][0], config_hash="oldcfg111111")
    rec_b = dict(summary["records"][1], config_hash="newcfg222222")
    mixed = summarize_records(
        [rec_a, rec_b],
        mode="quick",
        runs_per_case=1,
        model=cfg.llm.model,
        prompt_version=cfg.orchestrator.prompt_version,
        cold_start_ms=100.0,
    )
    assert mixed["generation_settings_changed_mid_run"] is True
    assert mixed["caveat"] == IN_SAMPLE_MIXED_CAVEAT
    assert set(mixed["by_config_hash"].keys()) == {"oldcfg111111", "newcfg222222"}


def test_heldout_save_and_eval_scripts_with_temp_files(tmp_path: Path) -> None:
    q_path = tmp_path / "heldout_q.json"
    out_path = tmp_path / "heldout_out.json"
    save_heldout_questions(
        [
            {
                "id": "heldout_01",
                "question": "Is my SSD NVMe?",
                "expected_facts": ["nvme"],
                "forbidden_substrings": ["999 TB"],
            }
        ],
        dest=q_path,
    )
    cfg = load_config(load_env_file=False)
    runner = FixtureRunner(FIXTURES_ROOT / "laptop_2slots_1populated")
    summary = run_heldout_evaluation(
        questions_path=q_path,
        output_path=out_path,
        llm=_StubEvalLLM(),
        runner=runner,
        cfg=cfg,
    )
    assert out_path.is_file()
    assert summary["evaluation_type"] == "Held-out (not used for tuning)"
    assert summary["human_authored_questions"] is True
    assert summary["metrics"]["answer_fact_accuracy_pct"] == 100.0
    assert summary["metrics"]["thinking_leak_rate_pct"] == 0.0
