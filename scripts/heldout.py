#!/usr/bin/env python3
"""Human-only held-out question collector (`make heldout`).

Prompts the human operator to author 10+ brand-new questions about THIS real
machine along with expected facts from their own knowledge. Never runs the model
or displays any model output while collecting questions.
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_HELDOUT_QUESTIONS = PROJECT_ROOT / "data" / "heldout_questions.json"


def save_heldout_questions(
    questions: list[dict[str, object]],
    dest: Path = DEFAULT_HELDOUT_QUESTIONS,
) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "created_utc": datetime.now(UTC).isoformat(),
        "human_authored": True,
        "note": "Held-out evaluation questions authored by the human without seeing model output.",
        "questions": questions,
    }
    dest.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return dest


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Interactively record human-only held-out questions (shows no model output)."
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_HELDOUT_QUESTIONS,
        help="Path to write held-out questions JSON.",
    )
    args = parser.parse_args()

    print("=== Human-Only Held-Out Question Collector ===")
    print("Type at least 10 NEW questions about this real machine.")
    print("For each question, enter comma-separated expected facts (substrings/numbers)")
    print("that a correct answer must contain. Press Enter on an empty question to finish.\n")

    questions: list[dict[str, object]] = []
    idx = 1
    while True:
        try:
            q = input(f"Q{idx} (empty to finish): ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not q:
            if len(questions) < 10:
                confirm = input(
                    f"Only {len(questions)} question(s) entered (recommended >= 10). Finish anyway? [y/N]: "
                ).strip().lower()
                if confirm != "y":
                    continue
            break
        facts_raw = input("  Expected facts (comma-separated, e.g. '16, DDR4, NVMe'): ").strip()
        expected_facts = [f.strip() for f in facts_raw.split(",") if f.strip()]
        forbidden_raw = input("  Forbidden substrings (optional, comma-separated): ").strip()
        forbidden = [f.strip() for f in forbidden_raw.split(",") if f.strip()]

        questions.append(
            {
                "id": f"heldout_{idx:02d}",
                "question": q,
                "expected_facts": expected_facts,
                "forbidden_substrings": forbidden,
            }
        )
        idx += 1

    if not questions:
        print("No questions recorded; exiting without writing.")
        return 1

    saved = save_heldout_questions(questions, args.out)
    print(f"\nSaved {len(questions)} human-authored held-out question(s) to {saved}")
    print("Next step: run `make eval-heldout` once on the frozen system.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
