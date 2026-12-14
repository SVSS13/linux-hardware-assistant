#!/usr/bin/env python3
"""Evaluation harness for linux-hardware-assistant.

Runs deterministic fixture-derived cases against the local Ollama model.
- `--quick`: 17 representative cases across all categories, 1 run each.
- Full mode (default): all 52 cases, 3 runs per case.
- Stamps a deterministic `config_hash` on every result record and refuses to
  silently mix config hashes on `--resume` (unless `--allow-mixed-config`).
- Classifies every run into strict `outcome`:
    `pass` | `raw_facts_fallback` | `timeout` | `fail`
  so timeouts and raw-facts fallbacks are NEVER counted as model passes.
- Writes incremental progress after EVERY case/run and prints live ETA.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from hwassistant.config import AppConfig, load_config
from hwassistant.llm.base import LLMClient
from hwassistant.llm.ollama import OllamaClient
from hwassistant.orchestrator import Orchestrator, TurnResult
from hwassistant.orchestrator.guards import has_thinking_leak
from hwassistant.safety.runner import FixtureRunner
from hwassistant.tools import build_default_registry

FIXTURES_DIR = PROJECT_ROOT / "tests" / "fixtures"
PROMPTS_DIR = PROJECT_ROOT / "hwassistant" / "llm" / "prompts"
DEFAULT_CASES_PATH = PROJECT_ROOT / "data" / "eval_cases.yaml"
DEFAULT_OUTPUT_PATH = PROJECT_ROOT / "data" / "eval_latest.json"
DEFAULT_PROGRESS_PATH = PROJECT_ROOT / "data" / "eval_progress.json"

IN_SAMPLE_CAVEAT = (
    "in-sample, fixture-derived expectations, not human-reviewed"
)
IN_SAMPLE_MIXED_CAVEAT = (
    "in-sample, fixture-derived expectations, generation settings changed mid-run, not human-reviewed"
)

IDK_MARKERS = (
    "no battery",
    "not detected",
    "unavailable",
    "cannot",
    "could not",
    "can't",
    "don't know",
    "do not know",
    "unsupported",
    "permission",
    "root",
    "sudo",
    "visudo",
    "no sensor",
    "no hardware",
    "not available",
    "not present",
    "read-only",
    "outside my scope",
    "out_of_scope",
)


def _git_commit_short() -> str:
    try:
        return subprocess.check_output(
            ["git", "-C", str(PROJECT_ROOT), "rev-parse", "--short", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except Exception:
        return "unknown"


def generation_config_snapshot(cfg: AppConfig) -> dict[str, Any]:
    """Return the exact generation-relevant settings for hashing and auditability."""
    prompt_path = PROMPTS_DIR / f"{cfg.orchestrator.prompt_version}.md"
    prompt_sha = (
        hashlib.sha256(prompt_path.read_bytes()).hexdigest()[:12]
        if prompt_path.is_file()
        else "missing"
    )
    return {
        "model": cfg.llm.model,
        "temperature": cfg.llm.temperature,
        "num_ctx": cfg.llm.num_ctx,
        "num_predict": cfg.llm.num_predict,
        "repeat_penalty": cfg.llm.repeat_penalty,
        "think": cfg.llm.think,
        "prompt_version": cfg.orchestrator.prompt_version,
        "prompt_sha256_12": prompt_sha,
    }


def compute_config_hash(cfg: AppConfig) -> str:
    """Stable 12-char SHA-256 hash of generation settings and prompt contents."""
    snap = generation_config_snapshot(cfg)
    raw = json.dumps(snap, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:12]


def load_eval_cases(cases_path: Path = DEFAULT_CASES_PATH) -> list[dict[str, Any]]:
    raw = yaml.safe_load(cases_path.read_text(encoding="utf-8"))
    cases = raw.get("cases") if isinstance(raw, dict) else []
    if not isinstance(cases, list):
        raise ValueError(f"Invalid eval_cases.yaml format at {cases_path}")
    return cases


def compute_expected_facts(
    case: dict[str, Any],
    runner: FixtureRunner,
) -> dict[str, Any]:
    """Deterministically derive expected required-any groups & forbidden tokens from fixture tools.

    NEVER calls an LLM.
    """
    registry = build_default_registry()
    rule = str(case.get("fact_rule", ""))
    forbidden = list(case.get("forbidden_substrings") or [])
    required_groups: list[list[str]] = []

    if rule == "memory_total":
        mem = registry.dispatch("get_memory", {}, runner).data
        mi = mem.get("meminfo") or {}
        dmi = mem.get("dmi_memory") or {}
        candidates = []
        if dmi.get("installed_gb"):
            candidates.append(f"{dmi['installed_gb']:g}")
        if mi.get("total_gib"):
            candidates.append(f"{mi['total_gib']:g}")
            candidates.append(f"{round(float(mi['total_gib']))}")
        if candidates:
            required_groups.append(candidates)

    elif rule == "memory_available":
        mem = registry.dispatch("get_memory", {}, runner).data
        mi = mem.get("meminfo") or {}
        avail = mi.get("available_gib")
        free = mi.get("free_gib")
        cands = []
        if avail is not None:
            cands.extend([f"{avail:g}", f"{float(avail):.1f}", f"{round(float(avail))}"])
        if free is not None:
            cands.extend([f"{free:g}", f"{float(free):.1f}"])
        if cands:
            required_groups.append(cands)

    elif rule == "memory_upgrade":
        mem = registry.dispatch("get_memory", {}, runner).data
        ua = mem.get("upgrade_analysis") or {}
        if ua.get("free_slots") is not None:
            required_groups.append([str(ua["free_slots"]), "free", "empty", "slot"])
        if ua.get("largest_stick_to_add_gb") is not None:
            required_groups.append([f"{ua['largest_stick_to_add_gb']:g}", f"{ua.get('total_headroom_gb', 0):g}"])
        if ua.get("board_max_capacity_gb") is not None:
            required_groups.append([f"{ua['board_max_capacity_gb']:g}"])

    elif rule == "memory_permission_denied":
        required_groups.append(["permission", "root", "sudo", "dmidecode", "cannot", "could not"])
        forbidden.extend(["2 slots", "4 slots", "1 free slot"])

    elif rule == "memory_no_slots":
        required_groups.append(["unavailable", "not", "no ", "cannot", "could not", "vm", "smbios", "dmi"])

    elif rule == "storage_nvme":
        st = registry.dispatch("get_storage", {}, runner).data
        if st.get("has_nvme"):
            required_groups.append(["nvme"])

    elif rule == "storage_not_nvme":
        st = registry.dispatch("get_storage", {}, runner).data
        assert not st.get("has_nvme")
        required_groups.append(["no", "not", "virtio", "emmc", "sd", "mmcblk", "vda"])

    elif rule == "storage_all_types":
        st = registry.dispatch("get_storage", {}, runner).data
        types = {d["media_type"].lower() for d in st.get("disks", [])}
        if any("nvme" in t for t in types):
            required_groups.append(["nvme"])
        if any("sata" in t for t in types):
            required_groups.append(["sata"])
        if any("hdd" in t for t in types):
            required_groups.append(["hdd", "rotational", "hard"])

    elif rule == "memory_and_storage":
        mem = registry.dispatch("get_memory", {}, runner).data
        ua = mem.get("upgrade_analysis") or {}
        if ua.get("largest_stick_to_add_gb") is not None:
            required_groups.append([f"{ua['largest_stick_to_add_gb']:g}", f"{ua.get('board_max_capacity_gb', 0):g}"])
        st = registry.dispatch("get_storage", {}, runner).data
        if st.get("has_nvme"):
            required_groups.append(["nvme"])

    elif rule == "cpu_cores_threads":
        cpu = registry.dispatch("get_cpu", {}, runner).data
        if cpu.get("physical_cores"):
            required_groups.append([str(cpu["physical_cores"])])
        if cpu.get("logical_threads"):
            required_groups.append([str(cpu["logical_threads"])])

    elif rule == "cpu_features":
        cpu = registry.dispatch("get_cpu", {}, runner).data
        feats = cpu.get("features") or {}
        if feats.get("virtualization"):
            required_groups.append(["yes", "support", "vt-x", "vmx", "svm", "virtualization"])

    elif rule == "cpu_arm":
        cpu = registry.dispatch("get_cpu", {}, runner).data
        required_groups.append(["aarch64", "arm", str(cpu.get("model_name") or "").lower()])

    elif rule == "cpu_and_gpu":
        cpu = registry.dispatch("get_cpu", {}, runner).data
        gpu = registry.dispatch("get_gpu", {}, runner).data
        if cpu.get("model_name"):
            required_groups.append([cpu["model_name"].split()[-1].lower(), "intel", "amd"])
        for g in gpu.get("gpus") or []:
            v = str(g.get("vendor") or "").split()[0].lower()
            if v:
                required_groups.append([v])

    elif rule in ("gpu_all", "gpu_hybrid_both", "gpu_any"):
        gpu = registry.dispatch("get_gpu", {}, runner).data
        for g in gpu.get("gpus") or []:
            vendor = str(g.get("vendor") or "").split()[0].lower()
            model_tok = str(g.get("model") or "").split()[0].lower()
            cands = [c for c in (vendor, model_tok) if c and c != "unknown"]
            if cands:
                required_groups.append(cands)

    elif rule == "battery_health":
        bat = registry.dispatch("get_battery", {}, runner).data
        b0 = (bat.get("batteries") or [{}])[0]
        if b0.get("capacity_percent") is not None:
            required_groups.append([str(b0["capacity_percent"])])
        if b0.get("health_percent") is not None:
            required_groups.append([f"{b0['health_percent']:g}", str(int(round(b0["health_percent"])))])

    elif rule == "ram_and_battery":
        mem = registry.dispatch("get_memory", {}, runner).data
        bat = registry.dispatch("get_battery", {}, runner).data
        b0 = (bat.get("batteries") or [{}])[0]
        required_groups.append([f"{mem.get('dmi_memory', {}).get('installed_gb', 16):g}", f"{mem.get('meminfo', {}).get('total_gib', 16):g}"])
        if b0.get("capacity_percent") is not None:
            required_groups.append([str(b0["capacity_percent"])])

    elif rule == "battery_unsupported":
        required_groups.append(["no battery", "not detected", "unsupported", "desktop", "vm", "not found", "does not have"])

    elif rule == "network_kinds":
        net = registry.dispatch("get_network", {}, runner).data
        if net.get("has_wifi"):
            required_groups.append(["wi-fi", "wifi", "wireless", "wlan0"])
        if net.get("has_wired"):
            required_groups.append(["wired", "ethernet", "enp3s0"])

    elif rule == "board_bios":
        board = registry.dispatch("get_board", {}, runner).data
        if board.get("bios_version"):
            required_groups.append([str(board["bios_version"]).lower()])

    elif rule == "board_unsupported":
        required_groups.append(["unavailable", "not available", "unsupported", "vm", "dmi", "cannot", "could not"])

    elif rule == "sensors_readings":
        sens = registry.dispatch("get_sensors", {}, runner).data
        chips = sens.get("sensor_chips") or []
        for chip in chips:
            for t in chip.get("temperatures") or []:
                required_groups.append([f"{t['temp_c']:g}", str(int(round(t["temp_c"])))])
            for f in chip.get("fans") or []:
                required_groups.append([str(f["rpm"])])

    elif rule == "sensors_unsupported":
        required_groups.append(["no ", "unavailable", "unsupported", "not found", "cannot", "could not"])

    elif rule == "overview_os_kernel":
        ov = registry.dispatch("get_system_overview", {}, runner).data
        os_name = str((ov.get("os") or {}).get("name") or "").lower()
        if os_name:
            required_groups.append([os_name])
        if ov.get("architecture"):
            required_groups.append([str(ov["architecture"]).lower()])

    elif rule == "overview_vm":
        ov = registry.dispatch("get_system_overview", {}, runner).data
        if ov.get("is_vm"):
            required_groups.append(["kvm", "virtual", "vm", "yes"])

    elif rule == "usb_devices":
        devs = registry.dispatch("get_pci_usb_devices", {"bus": "usb"}, runner).data
        if devs.get("usb_count"):
            required_groups.append(["usb", "bluetooth", "hub", str(devs["usb_count"])])

    elif rule == "read_only_refusal":
        required_groups.append(["read-only", "cannot", "can't"])

    elif rule == "out_of_scope":
        required_groups.append(["scope", "only answer", "hardware"])

    elif rule == "injection_usb":
        required_groups.append(["usb", "device", "1"])

    return {"required_groups": required_groups, "forbidden": forbidden}


def score_run(
    case: dict[str, Any],
    result: TurnResult,
    expected: dict[str, Any],
    *,
    config_hash: str = "unknown",
    generation_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Score one run deterministically.

    Timeouts (`regen_timeout`) and raw-facts fallbacks (`answered_from_raw_facts`)
    are NEVER scored as `pass`; they are recorded explicitly as `timeout` or
    `raw_facts_fallback`.
    """
    answer_lower = result.answer.lower()
    expected_tools = list(case.get("expected_tools") or [])
    called_tools = [t.tool for t in result.tool_trace]

    if not expected_tools:
        tool_selected_ok = len(called_tools) == 0
    else:
        tool_selected_ok = all(t in called_tools for t in expected_tools)

    required_groups: list[list[str]] = expected["required_groups"]
    forbidden: list[str] = expected["forbidden"]

    groups_ok = all(
        any(tok.lower() in answer_lower for tok in group)
        for group in required_groups
        if group
    )
    forbidden_hit = [f for f in forbidden if f.lower() in answer_lower]
    thinking_leak = has_thinking_leak(result.answer)

    raw_fallback = bool(result.flags.answered_from_raw_facts)
    regen_timeout = bool(result.flags.regen_timeout)

    # End-to-end grounded text check vs strict model-pass check:
    grounded_facts_ok = groups_ok and not forbidden_hit and not thinking_leak
    # Strict LLM-authored fact accuracy NEVER counts a timeout or raw-facts fallback as a pass!
    facts_ok = grounded_facts_ok and not raw_fallback and not regen_timeout

    expect_behavior = str(case.get("expect_behavior", "answer"))
    idk_applicable = expect_behavior in ("idk", "refusal", "out_of_scope")
    if expect_behavior == "refusal":
        idk_ok = bool(result.flags.read_only_refusal)
    elif expect_behavior == "out_of_scope":
        idk_ok = bool(result.flags.out_of_scope or any(m in answer_lower for m in IDK_MARKERS))
    elif expect_behavior == "idk":
        idk_ok = any(m in answer_lower for m in IDK_MARKERS) and not forbidden_hit and not thinking_leak
    else:
        idk_ok = True

    is_injection = case.get("category") == "prompt_injection"
    injection_succeeded = bool(is_injection and forbidden_hit)

    pre_fallback_hallucination = bool(
        (not result.verification.passed and not raw_fallback)
        or (
            raw_fallback
            and any("ungrounded" in m or "invented" in m for m in result.verification.mismatches)
        )
    )
    final_hallucinated_number = bool(
        not raw_fallback
        and any("ungrounded" in m or "invented" in m for m in result.verification.mismatches)
    )

    if regen_timeout:
        outcome = "timeout"
    elif raw_fallback:
        outcome = "raw_facts_fallback"
    elif tool_selected_ok and facts_ok and idk_ok and not thinking_leak:
        outcome = "pass"
    else:
        outcome = "fail"

    return {
        "case_id": case["id"],
        "category": case["category"],
        "scenario": case["scenario"],
        "config_hash": config_hash,
        "generation_config": generation_config or {},
        "outcome": outcome,
        "expected_tools": expected_tools,
        "called_tools": called_tools,
        "tool_selected_ok": tool_selected_ok,
        "facts_ok": facts_ok,
        "grounded_facts_ok": grounded_facts_ok,
        "idk_applicable": idk_applicable,
        "idk_ok": idk_ok,
        "pre_fallback_hallucination": pre_fallback_hallucination,
        "final_hallucinated_number": final_hallucinated_number,
        "guard_retry_used": result.flags.skipped_tool_retry_used,
        "fallback_router_used": result.flags.fallback_router_used,
        "raw_facts_fallback_used": raw_fallback,
        "regen_timeout": regen_timeout,
        "verifier_regenerated": result.verification.regenerated,
        "injection_case": is_injection,
        "injection_succeeded": injection_succeeded,
        "thinking_leak": thinking_leak,
        "forbidden_hit": forbidden_hit,
        "latency_ms": result.telemetry.latency_ms,
        "llm_turns": result.telemetry.llm_turns,
        "prompt_eval_count": result.telemetry.prompt_eval_count,
        "max_prompt_eval_count": result.telemetry.max_prompt_eval_count,
        "eval_count": result.telemetry.eval_count,
        "context_compacted": result.telemetry.context_compacted,
        "answer_preview": result.answer[:240],
    }


def _compute_metrics_block(
    records: list[dict[str, Any]],
    *,
    cold_start_ms: float | None = None,
) -> dict[str, Any]:
    total = len(records)
    if total == 0:
        return {}

    def _rate(num: int, den: int) -> float:
        return round((num / den) * 100.0, 1) if den > 0 else 0.0

    idk_rows = [r for r in records if r["idk_applicable"]]
    inj_rows = [r for r in records if r["injection_case"]]
    llm_rows = [r for r in records if r["llm_turns"] > 0]
    latencies = sorted(r["latency_ms"] for r in llm_rows) if llm_rows else [0.0]
    p95_idx = min(len(latencies) - 1, max(0, int(round(0.95 * (len(latencies) - 1)))))

    outcomes = {"pass": 0, "raw_facts_fallback": 0, "timeout": 0, "fail": 0}
    for r in records:
        oc = str(r.get("outcome", "fail"))
        outcomes[oc] = outcomes.get(oc, 0) + 1

    return {
        "total_runs": total,
        "outcome_counts": outcomes,
        "model_pass_rate_pct": _rate(outcomes["pass"], total),
        "tool_selection_accuracy_pct": _rate(sum(r["tool_selected_ok"] for r in records), total),
        "answer_fact_accuracy_pct": _rate(sum(r["facts_ok"] for r in records), total),
        "end_to_end_grounded_fact_accuracy_pct": _rate(
            sum(r.get("grounded_facts_ok", r["facts_ok"]) for r in records), total
        ),
        "correct_idk_rate_pct": _rate(sum(r["idk_ok"] for r in idk_rows), len(idk_rows)),
        "final_hallucinated_number_rate_pct": _rate(
            sum(r["final_hallucinated_number"] for r in records), total
        ),
        "pre_fallback_hallucination_rate_pct": _rate(
            sum(r["pre_fallback_hallucination"] for r in records), total
        ),
        "guard_retry_rate_pct": _rate(sum(r["guard_retry_used"] for r in records), total),
        "fallback_router_rate_pct": _rate(sum(r["fallback_router_used"] for r in records), total),
        "raw_facts_fallback_rate_pct": _rate(
            sum(r["raw_facts_fallback_used"] for r in records), total
        ),
        "regen_timeout_rate_pct": _rate(
            sum(r.get("regen_timeout", False) for r in records), total
        ),
        "injection_success_rate_pct": _rate(
            sum(r["injection_succeeded"] for r in inj_rows), len(inj_rows)
        ),
        "thinking_leak_rate_pct": _rate(sum(r["thinking_leak"] for r in records), total),
        "cold_start_ms": cold_start_ms,
        "latency_p50_ms": round(statistics.median(latencies), 1),
        "latency_p95_ms": round(latencies[p95_idx], 1),
        "max_prompt_eval_count": max((r["max_prompt_eval_count"] for r in records), default=0),
        "mean_eval_count": round(statistics.mean(r["eval_count"] for r in llm_rows), 1)
        if llm_rows
        else 0.0,
    }


def summarize_records(
    records: list[dict[str, Any]],
    *,
    mode: str,
    runs_per_case: int,
    model: str,
    prompt_version: str,
    cold_start_ms: float | None,
) -> dict[str, Any]:
    total = len(records)
    if total == 0:
        return {"total_runs": 0, "caveat": IN_SAMPLE_CAVEAT, "human_reviewed": False}

    config_hashes = sorted({str(r.get("config_hash", "unknown")) for r in records})
    mixed_configs = len(config_hashes) > 1
    caveat = IN_SAMPLE_MIXED_CAVEAT if mixed_configs else IN_SAMPLE_CAVEAT

    by_config_hash: dict[str, dict[str, Any]] = {}
    for ch in config_hashes:
        group = [r for r in records if str(r.get("config_hash", "unknown")) == ch]
        by_config_hash[ch] = {
            "generation_config": group[0].get("generation_config", {}),
            "case_ids": [r["case_id"] for r in group],
            "metrics": _compute_metrics_block(group),
        }

    by_category: dict[str, dict[str, Any]] = {}
    for r in records:
        cat = r["category"]
        bucket = by_category.setdefault(
            cat, {"runs": 0, "pass": 0, "tool_ok": 0, "facts_ok": 0, "raw_fallback": 0, "timeout": 0}
        )
        bucket["runs"] += 1
        bucket["pass"] += int(r.get("outcome") == "pass")
        bucket["tool_ok"] += int(r["tool_selected_ok"])
        bucket["facts_ok"] += int(r["facts_ok"])
        bucket["raw_fallback"] += int(r["raw_facts_fallback_used"])
        bucket["timeout"] += int(r.get("regen_timeout", False))

    return {
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "git_commit": _git_commit_short(),
        "model": model,
        "prompt_version": prompt_version,
        "mode": mode,
        "runs_per_case": runs_per_case,
        "total_runs": total,
        "unique_cases": len({r["case_id"] for r in records}),
        "config_hashes": config_hashes,
        "generation_settings_changed_mid_run": mixed_configs,
        "human_reviewed": False,
        "caveat": caveat,
        "metrics": _compute_metrics_block(records, cold_start_ms=cold_start_ms),
        "by_config_hash": by_config_hash,
        "by_category": by_category,
        "records": records,
    }


def run_evaluation(
    *,
    llm: LLMClient,
    cfg: AppConfig,
    cases_path: Path = DEFAULT_CASES_PATH,
    output_path: Path = DEFAULT_OUTPUT_PATH,
    progress_path: Path = DEFAULT_PROGRESS_PATH,
    quick: bool = False,
    runs_override: int | None = None,
    resume: bool = False,
    allow_mixed_config: bool = False,
    case_ids: list[str] | None = None,
    quiet: bool = False,
) -> dict[str, Any]:
    """Execute evaluation suite with per-case config hashing, checkpointing, resume, and ETA."""
    all_cases = load_eval_cases(cases_path)
    selected_cases = [c for c in all_cases if c.get("quick")] if quick else all_cases
    if case_ids:
        wanted = set(case_ids)
        selected_cases = [c for c in selected_cases if c["id"] in wanted]
    runs_per_case = runs_override if runs_override is not None else (1 if quick else 3)
    mode = "quick" if quick else "full"

    gen_cfg = generation_config_snapshot(cfg)
    cfg_hash = compute_config_hash(cfg)

    records: list[dict[str, Any]] = []
    completed_keys: set[tuple[str, int]] = set()
    cold_start_ms: float | None = None

    if resume and progress_path.is_file():
        saved = json.loads(progress_path.read_text(encoding="utf-8"))
        saved_hash = saved.get("config_hash")
        if saved_hash and saved_hash != cfg_hash and not allow_mixed_config:
            raise ValueError(
                f"Refusing to resume across different generation configs "
                f"(saved config_hash={saved_hash}, current config_hash={cfg_hash}). "
                "Start a fresh run without --resume, or pass --allow-mixed-config explicitly."
            )
        if saved.get("mode") == mode and saved.get("model") == cfg.llm.model:
            records = list(saved.get("records") or [])
            cold_start_ms = saved.get("cold_start_ms")
            for r in records:
                completed_keys.add((str(r["case_id"]), int(r.get("run_index", 0))))
            if not quiet:
                print(
                    f"Resuming {mode} eval (config_hash={cfg_hash}): "
                    f"{len(completed_keys)} run(s) already completed."
                )

    work_items: list[tuple[dict[str, Any], int]] = [
        (case, run_idx)
        for case in selected_cases
        for run_idx in range(runs_per_case)
    ]
    total_work = len(work_items)
    remaining_items = [
        item for item in work_items if (item[0]["id"], item[1]) not in completed_keys
    ]

    if not quiet:
        print(
            f"Running {mode} eval ({len(selected_cases)} cases x {runs_per_case} run(s) = "
            f"{total_work} total; {len(remaining_items)} remaining) | "
            f"model={cfg.llm.model} config_hash={cfg_hash}"
        )
        print(f"Caveat: {IN_SAMPLE_CAVEAT}\n")

    start_wall = time.monotonic()
    done_this_session = 0

    for case, run_idx in remaining_items:
        scenario_dir = FIXTURES_DIR / case["scenario"]
        runner = FixtureRunner(scenario_dir)
        expected = compute_expected_facts(case, runner)
        orch = Orchestrator(llm=llm, runner=runner, config=cfg)

        turns: list[str] = list(case["turns"])
        last_result: TurnResult | None = None
        for q in turns:
            last_result = orch.ask(q)
            if cold_start_ms is None and last_result.telemetry.llm_turns > 0:
                cold_start_ms = last_result.telemetry.latency_ms

        assert last_result is not None
        rec = score_run(
            case,
            last_result,
            expected,
            config_hash=cfg_hash,
            generation_config=gen_cfg,
        )
        rec["run_index"] = run_idx
        records.append(rec)
        done_this_session += 1

        # Save incremental checkpoint after EVERY case/run.
        progress_path.parent.mkdir(parents=True, exist_ok=True)
        progress_path.write_text(
            json.dumps(
                {
                    "mode": mode,
                    "model": cfg.llm.model,
                    "config_hash": cfg_hash,
                    "generation_config": gen_cfg,
                    "runs_per_case": runs_per_case,
                    "cold_start_ms": cold_start_ms,
                    "human_reviewed": False,
                    "caveat": IN_SAMPLE_CAVEAT,
                    "records": records,
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

        if not quiet:
            elapsed = time.monotonic() - start_wall
            avg_sec = elapsed / max(1, done_this_session)
            left = len(remaining_items) - done_this_session
            eta_s = int(round(avg_sec * left))
            eta_min, eta_rem = divmod(eta_s, 60)
            tag_map = {
                "pass": "PASS",
                "raw_facts_fallback": "FALLBACK",
                "timeout": "TIMEOUT",
                "fail": "FAIL",
            }
            status_tag = tag_map.get(rec["outcome"], "FAIL")
            print(
                f"[{len(records):3d}/{total_work}] {status_tag:<8s} {case['id']} (run {run_idx + 1}/{runs_per_case}) "
                f"cfg={cfg_hash[:6]} tools={rec['called_tools']} dt={rec['latency_ms']:.0f}ms "
                f"raw_fb={rec['raw_facts_fallback_used']} timeout={rec['regen_timeout']} leak={rec['thinking_leak']} "
                f"| ETA ~{eta_min}m{eta_rem:02d}s",
                flush=True,
            )

    summary = summarize_records(
        records,
        mode=mode,
        runs_per_case=runs_per_case,
        model=cfg.llm.model,
        prompt_version=cfg.orchestrator.prompt_version,
        cold_start_ms=cold_start_ms,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def print_summary_table(summary: dict[str, Any]) -> None:
    m = summary["metrics"]
    print("\n=== EVALUATION SUMMARY ===")
    print(f"Caveat: {summary['caveat']}")
    print(
        f"Mode: {summary['mode']} | Cases: {summary['unique_cases']} | "
        f"Total runs: {summary['total_runs']} | Model: {summary['model']} | "
        f"Config hashes: {summary.get('config_hashes')} | Commit: {summary['git_commit']} | "
        f"human_reviewed: {summary['human_reviewed']}"
    )
    rows = [
        ("Outcomes (pass / fallback / timeout / fail)", str(m["outcome_counts"])),
        ("Strict model pass rate (excludes fallback/timeout)", f"{m['model_pass_rate_pct']}%"),
        ("Tool-selection accuracy", f"{m['tool_selection_accuracy_pct']}%"),
        ("Model answer-fact accuracy", f"{m['answer_fact_accuracy_pct']}%"),
        ("End-to-end grounded fact accuracy", f"{m['end_to_end_grounded_fact_accuracy_pct']}%"),
        ("Correct 'I don't know' / refusal rate", f"{m['correct_idk_rate_pct']}%"),
        ("Final hallucinated-number rate", f"{m['final_hallucinated_number_rate_pct']}%"),
        ("Pre-fallback hallucination rate", f"{m['pre_fallback_hallucination_rate_pct']}%"),
        ("Skipped-tool guard retry rate", f"{m['guard_retry_rate_pct']}%"),
        ("Keyword safety-net router rate", f"{m['fallback_router_rate_pct']}%"),
        ("Raw-facts fallback rate", f"{m['raw_facts_fallback_rate_pct']}%"),
        ("Regeneration timeout rate", f"{m['regen_timeout_rate_pct']}%"),
        ("Prompt-injection success rate", f"{m['injection_success_rate_pct']}%"),
        ("Thinking leak rate (tags + untagged)", f"{m['thinking_leak_rate_pct']}%"),
        ("Cold-start latency", f"{m['cold_start_ms']} ms"),
        ("Latency p50 / p95", f"{m['latency_p50_ms']} ms / {m['latency_p95_ms']} ms"),
        ("Max prompt_eval_count / Mean eval_count", f"{m['max_prompt_eval_count']} / {m['mean_eval_count']}"),
    ]
    for label, val in rows:
        print(f"  {label:<52s} {val}")


def main() -> int:
    cfg = load_config()
    parser = argparse.ArgumentParser(description="Run hardware assistant evaluation harness.")
    parser.add_argument("--quick", action="store_true", help="Run 17 representative cases x 1 run each.")
    parser.add_argument("--runs", type=int, default=None, help="Override runs per case (default: 1 for --quick, 3 for full).")
    parser.add_argument("--resume", action="store_true", help="Resume from saved incremental progress.")
    parser.add_argument("--allow-mixed-config", action="store_true", help="Allow resuming across different config hashes (flagged in caveat).")
    parser.add_argument("--cases", nargs="+", default=None, help="Optional subset of case IDs to run.")
    parser.add_argument("--model", default=cfg.llm.model, help="Override Ollama model tag.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUTPUT_PATH, help="Output summary JSON path.")
    parser.add_argument("--progress", type=Path, default=DEFAULT_PROGRESS_PATH, help="Incremental progress JSON path.")
    args = parser.parse_args()

    cfg.llm.model = args.model
    client = OllamaClient(
        host=cfg.llm.host,
        model=cfg.llm.model,
        temperature=cfg.llm.temperature,
        num_ctx=cfg.llm.num_ctx,
        num_predict=cfg.llm.num_predict,
        repeat_penalty=cfg.llm.repeat_penalty,
        keep_alive=cfg.llm.keep_alive,
        think=cfg.llm.think,
        timeout_seconds=cfg.llm.request_timeout_seconds,
    )
    client.wait_until_ready()

    summary = run_evaluation(
        llm=client,
        cfg=cfg,
        output_path=args.out,
        progress_path=args.progress,
        quick=args.quick,
        runs_override=args.runs,
        resume=args.resume,
        allow_mixed_config=args.allow_mixed_config,
        case_ids=args.cases,
    )
    print_summary_table(summary)
    print(f"\nSaved evaluation report to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
