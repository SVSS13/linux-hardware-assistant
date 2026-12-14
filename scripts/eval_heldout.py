#!/usr/bin/env python3
"""Run the frozen system ONCE on the human-authored held-out set (`make eval-heldout`).

Uses the real machine (RealRunner), zero config changes, and records git commit,
model, prompt version, and redacted results to `data/heldout_latest.json`.
"""

from __future__ import annotations

import argparse
import getpass
import json
import socket
import statistics
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from hwassistant.config import AppConfig, load_config
from hwassistant.llm.base import LLMClient
from hwassistant.llm.ollama import OllamaClient
from hwassistant.orchestrator import Orchestrator
from hwassistant.orchestrator.guards import has_thinking_leak
from hwassistant.safety.redact import redact
from hwassistant.safety.runner import CommandRunner, RealRunner

DEFAULT_QUESTIONS_PATH = PROJECT_ROOT / "data" / "heldout_questions.json"
DEFAULT_OUTPUT_PATH = PROJECT_ROOT / "data" / "heldout_latest.json"


def _git_commit() -> str:
    try:
        return subprocess.check_output(
            ["git", "-C", str(PROJECT_ROOT), "rev-parse", "--short", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except Exception:
        return "unknown"


def run_heldout_evaluation(
    *,
    questions_path: Path = DEFAULT_QUESTIONS_PATH,
    output_path: Path = DEFAULT_OUTPUT_PATH,
    llm: LLMClient,
    runner: CommandRunner,
    cfg: AppConfig,
) -> dict[str, Any]:
    if not questions_path.is_file():
        raise FileNotFoundError(
            f"Held-out questions file not found: {questions_path}. "
            "Run `make heldout` first so the human can author 10+ questions."
        )

    raw = json.loads(questions_path.read_text(encoding="utf-8"))
    items = raw.get("questions") or []
    literals = [getpass.getuser(), socket.gethostname()]

    records: list[dict[str, Any]] = []
    for item in items:
        orch = Orchestrator(llm=llm, runner=runner, config=cfg)
        q = str(item["question"])
        res = orch.ask(q)
        lower = res.answer.lower()

        expected_facts = [str(f) for f in (item.get("expected_facts") or [])]
        forbidden = [str(f) for f in (item.get("forbidden_substrings") or [])]

        facts_matched = all(f.lower() in lower for f in expected_facts)
        forbidden_hit = [f for f in forbidden if f.lower() in lower]
        leak = has_thinking_leak(res.answer)

        records.append(
            {
                "id": item.get("id"),
                "question": redact(q, extra_literals=literals),
                "tools": [t.tool for t in res.tool_trace],
                "facts_ok": facts_matched and not forbidden_hit and not leak,
                "thinking_leak": leak,
                "raw_facts_fallback": res.flags.answered_from_raw_facts,
                "verified": res.verification.passed,
                "latency_ms": res.telemetry.latency_ms,
                "answer_redacted": redact(res.answer, extra_literals=literals)[:300],
            }
        )

    total = len(records)
    latencies = [r["latency_ms"] for r in records] or [0.0]
    summary = {
        "evaluation_type": "Held-out (not used for tuning)",
        "human_authored_questions": True,
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "git_commit": _git_commit(),
        "model": cfg.llm.model,
        "prompt_version": cfg.orchestrator.prompt_version,
        "total_questions": total,
        "metrics": {
            "answer_fact_accuracy_pct": round(
                (sum(r["facts_ok"] for r in records) / total) * 100.0, 1
            )
            if total
            else 0.0,
            "raw_facts_fallback_rate_pct": round(
                (sum(r["raw_facts_fallback"] for r in records) / total) * 100.0, 1
            )
            if total
            else 0.0,
            "thinking_leak_rate_pct": round(
                (sum(r["thinking_leak"] for r in records) / total) * 100.0, 1
            )
            if total
            else 0.0,
            "latency_p50_ms": round(statistics.median(latencies), 1),
        },
        "records": records,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main() -> int:
    cfg = load_config()
    parser = argparse.ArgumentParser(
        description="Run the frozen system once on the human-authored held-out set."
    )
    parser.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS_PATH)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUTPUT_PATH)
    parser.add_argument("--dmidecode-file", type=Path, default=None)
    args = parser.parse_args()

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
    runner = RealRunner(dmidecode_snapshot_path=args.dmidecode_file)

    summary = run_heldout_evaluation(
        questions_path=args.questions,
        output_path=args.out,
        llm=client,
        runner=runner,
        cfg=cfg,
    )
    print(json.dumps(summary["metrics"], indent=2))
    print(f"Saved held-out evaluation to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
