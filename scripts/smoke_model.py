#!/usr/bin/env python3
"""Smoke-test local Ollama model tool-calling on 5 sample hardware questions.

Compares think=False vs think=True at temperature=0.0 on:
- tool-call validity (valid schema + registered tool + expected tool selected)
- tool-skip rate
- per-question and median/max latency
- thinking-text stripping cleanliness
"""

from __future__ import annotations

import argparse
import statistics
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from hwassistant.config import load_config
from hwassistant.llm.ollama import OllamaClient
from hwassistant.tools import build_default_registry

SYSTEM_PROMPT_PATH = PROJECT_ROOT / "hwassistant" / "llm" / "prompts" / "system_v1.md"

SMOKE_QUESTIONS: list[tuple[str, str]] = [
    ("How much RAM do I have?", "get_memory"),
    ("Is my SSD NVMe?", "get_storage"),
    ("What GPU do I have?", "get_gpu"),
    ("How many CPU cores and threads do I have?", "get_cpu"),
    ("What is my battery health percentage?", "get_battery"),
]


def run_mode(
    *,
    host: str,
    model: str,
    think: bool,
    num_ctx: int,
    keep_alive: str,
) -> dict[str, object]:
    registry = build_default_registry()
    tools = registry.ollama_tools()
    system_prompt = SYSTEM_PROMPT_PATH.read_text(encoding="utf-8")

    client = OllamaClient(
        host=host,
        model=model,
        temperature=0.0,
        num_ctx=num_ctx,
        keep_alive=keep_alive,
        think=think,
        timeout_seconds=120.0,
    )

    valid_calls = 0
    expected_hits = 0
    skipped_tools = 0
    thinking_leaks = 0
    latencies: list[float] = []
    details: list[dict[str, object]] = []

    for question, expected_tool in SMOKE_QUESTIONS:
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": question},
        ]
        reply = client.chat(messages, tools=tools)
        latencies.append(reply.latency_ms)

        if "<think>" in reply.content.lower() or "</think>" in reply.content.lower():
            thinking_leaks += 1

        called_names = [tc.name for tc in reply.tool_calls]
        if not called_names:
            skipped_tools += 1
            schema_valid = False
            matched_expected = False
        else:
            schema_valid = True
            for tc in reply.tool_calls:
                try:
                    registry._validator.validate(tc.name, tc.arguments)
                except Exception:
                    schema_valid = False
            if schema_valid:
                valid_calls += 1
            matched_expected = expected_tool in called_names
            if matched_expected:
                expected_hits += 1

        details.append(
            {
                "question": question,
                "expected": expected_tool,
                "called": called_names,
                "schema_valid": schema_valid,
                "matched_expected": matched_expected,
                "latency_ms": reply.latency_ms,
                "thinking_chars": len(reply.thinking or ""),
                "content_preview": reply.content[:80],
            }
        )

    return {
        "model": model,
        "think": think,
        "total": len(SMOKE_QUESTIONS),
        "valid_calls": valid_calls,
        "expected_hits": expected_hits,
        "skipped_tools": skipped_tools,
        "thinking_leaks": thinking_leaks,
        "p50_ms": round(statistics.median(latencies), 1),
        "max_ms": round(max(latencies), 1),
        "mean_ms": round(statistics.mean(latencies), 1),
        "details": details,
    }


def main() -> int:
    cfg = load_config()
    parser = argparse.ArgumentParser(description="Smoke-test local Ollama tool calling.")
    parser.add_argument("--model", default=cfg.llm.model, help="Ollama model tag to test.")
    parser.add_argument("--host", default=cfg.llm.host, help="Loopback Ollama host.")
    parser.add_argument(
        "--modes",
        nargs="+",
        choices=["false", "true"],
        default=["false", "true"],
        help="think flag values to benchmark.",
    )
    args = parser.parse_args()

    probe = OllamaClient(host=args.host, model=args.model, temperature=0.0)
    probe.wait_until_ready()
    show = probe.show_model(args.model)
    print(f"Model: {args.model}")
    print(f"Capabilities: {show.get('capabilities')}")
    print(f"Details: {show.get('details')}")
    print()

    for mode_str in args.modes:
        think_val = mode_str == "true"
        res = run_mode(
            host=args.host,
            model=args.model,
            think=think_val,
            num_ctx=cfg.llm.num_ctx,
            keep_alive=cfg.llm.keep_alive,
        )
        print(
            f"=== think={think_val} | valid={res['valid_calls']}/{res['total']} "
            f"| expected={res['expected_hits']}/{res['total']} "
            f"| skipped={res['skipped_tools']}/{res['total']} "
            f"| think_leaks={res['thinking_leaks']} "
            f"| p50={res['p50_ms']}ms mean={res['mean_ms']}ms max={res['max_ms']}ms ==="
        )
        for row in res["details"]:  # type: ignore[union-attr]
            print(
                f"  Q: {row['question']} -> called={row['called']} "
                f"(expected={row['expected']}, valid={row['schema_valid']}, "
                f"dt={row['latency_ms']}ms, think_chars={row['thinking_chars']})"
            )
        print()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
