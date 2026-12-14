# Independent Interviewer Evaluation Guide

This guide enables any technical interviewer or reviewer to independently inspect, test, and run the **Local Linux Hardware Q&A Assistant** from a clean clone — **without requiring personal API keys, cloud accounts, private credentials, SSH access, the author's machine, the author's Ollama instance, or private hardware data**.

Inference runs 100% locally through **Ollama** (`127.0.0.1:11434`). You can run the complete 148-test offline suite and frontend production build with **no Ollama and no root privileges**, and optionally install Ollama + `qwen3:4b` independently to test live tool-calling and the Inspector UI on your own machine.

---

## Evaluation Path A — Source Code Review

Inspect the engineering layers directly via repository-relative paths:

| Area | Key Files | What to Look For |
|---|---|---|
| **Architecture & Config** | `config.yaml`, `.env.example`, `hwassistant/config.py`, `Makefile` | Typed Pydantic v2 config, zero hardcoded secrets, explicit `temperature: 0.0`, `num_ctx: 4096`, `num_predict: 1024`, `repeat_penalty: 1.1`. |
| **Safety & Sandboxed Execution** | `hwassistant/safety/registry.py`, `hwassistant/safety/allowlist.py`, `hwassistant/safety/runner.py` | Immutable `MappingProxyType` static argv registry (`shell=False`), sanitized env (`LC_ALL=C`), 5 s timeout, 256 KB output cap, `realpath` symlink-escape guard, single exact `sudo -n` argv, bounded `BlockedAttemptLog`. |
| **Data Hygiene & Privacy** | `hwassistant/safety/redact.py`, `hwassistant/safety/sanitize.py`, `scripts/privacy_scan.py` | Multi-format MAC/UUID/IPv4/IPv6 (`ipaddress.IPv6Address`) redaction, ANSI/control-char stripping, `<<<UNTRUSTED_HARDWARE_DATA>>>` fencing, tracked-file & git-history scanner. |
| **Hardware Discovery & Parsers** | `hwassistant/parsers/*.py`, `hwassistant/tools/*.py`, `hwassistant/analysis/upgrade.py` | 10 typed domain tools returning normalized `ToolEnvelope`, parse-time dropping of DIMM serial/asset/part numbers and network MACs, fallback chains (`lscpu` -> `/proc/cpuinfo`, `lspci` -> `/sys/class/drm`), deterministic Python `upgrade_analysis`. |
| **Local LLM Adapter** | `hwassistant/llm/base.py`, `hwassistant/llm/ollama.py`, `hwassistant/llm/prompts/system_v1.md` | Direct `httpx` client (no LangChain), strict loopback guard (`127.0.0.0/8`, `::1`, `localhost`, unix socket), exponential backoff readiness wait, thinking-safe NDJSON streaming, `done_reason=="length"` untagged-thinking truncation detector. |
| **Orchestration & Grounding** | `hwassistant/orchestrator/loop.py`, `verifier.py`, `guards.py`, `router_fallback.py`, `cache.py` | Bounded 4-iteration loop, duplicate-tool dedup, multi-part question decomposition & partial-tool recovery, static/dynamic TTL cache, 3-stage context-budget compaction, structured-numeric-only grounding verifier (strict DDR `MT/s` vs `MHz` separation), raw-facts fallback. |
| **CLI & Local Web API** | `hwassistant/cli.py`, `hwassistant/web/api.py`, `hwassistant/web/security.py` | Streaming Typer+Rich CLI (`ask`, `chat`, `doctor`), loopback FastAPI with `LoopbackSecurityMiddleware` (Host allow-list, Origin/Referer checks, no wildcard CORS, read-only apart from `POST /chat`), zero duplicated core logic. |
| **Inspector UI & Analytics** | `frontend/src/App.tsx`, `frontend/src/api/`, `frontend/src/pages/`, `frontend/src/components/visuals/`, `frontend/src/components/analytics/` | React 19 + TypeScript + Vite + Tailwind + TanStack Query (no UI kit, no Three.js), lazy-loaded SVG hardware blueprint (`HardwareTopologyCard`), per-turn `PipelineTraceVisual`, real-data `EvalCharts`. |
| **Automated Tests & Fixtures** | `tests/test_*.py`, `tests/fixtures/*/` | 148 offline tests (including independent hardcoded denylist, 212-case fuzz test, symlink-escape test, socket no-egress test, malformed-parser matrix, API security tests) + 3 `@pytest.mark.live` tests + 11 sanitized hardware scenarios. |
| **Evaluation Harness** | `data/eval_cases.yaml`, `scripts/eval.py`, `scripts/heldout.py`, `scripts/eval_heldout.py`, `data/eval_latest.json` | 52 deterministic fixture-derived cases, SHA-256 `config_hash` provenance, strict `pass`/`raw_facts_fallback`/`timeout`/`fail` scoring, resumable checkpointing, separate human-only held-out scripts. |

---

## Evaluation Path B — Automated Offline Testing (No Ollama, No Root, No Hardware)

### Prerequisites
- Linux (or any POSIX system with Python 3.13; system packages for offline tests require only `python3.13` + `venv`, `git`, and optionally Node 20+/npm for the frontend build).
- Network is needed **only** during `make setup` / `npm --prefix frontend install` to install pinned packages into the local project folders. Zero network egress occurs during `make test`.

### Exact Supported Commands (Verified Against `Makefile`)

```zsh
# 1. Create local Python 3.13 venv and install pinned dependencies (~9–11 s)
make setup

# 2. Run the full offline test suite (148 tests, skips @pytest.mark.live by default)
make test

# 3. Verify zero local machine identifiers exist in tracked files or git history
make privacy-scan

# 4. Install frontend dependencies and verify strict TypeScript + Vite production build
npm --prefix frontend install
npm --prefix frontend run build

# 5. Inspect offline CLI diagnostics against a fixture scenario (no Ollama needed)
.venv/bin/python -m hwassistant.cli doctor --scenario permission_denied_dmidecode --no-ollama
```

### Expected Results & Scope Distinction
- `make test`: **148 passed, 3 deselected (`live`)** in ~1 second. Covers fixture-based hardware parsing, safety allow-list/denylist/fuzzing, redaction, symlink escape, loopback/no-egress enforcement, orchestrator/verifier behavior via stub LLMs, CLI slash commands, eval harness logic, and FastAPI security middleware.
- `make privacy-scan`: **0 leak hits** across tracked files and git history (reports only counts, never identifier values).
- `npm --prefix frontend run build`: **0 TypeScript/Vite errors**, emitting code-split bundles (`index.js`, lazy `HardwareTopologyCard.js`, lazy `EvalCharts.js`).
- **Limitation:** Path B uses deterministic fixtures (`FixtureRunner`) and stub LLMs — it does **not** exercise live Ollama inference or real host `/sys`/`/proc` commands. Use Path C for live model validation.

---

## Evaluation Path C — Independent Live Demonstration (Local Ollama)

No personal API keys or credentials are required. You run Ollama and the model locally on your own Linux machine.

1. **Clone the repository:**
   ```zsh
   git clone https://github.com/SVSS13/linux-hardware-assistant.git
   cd linux-hardware-assistant
   ```
2. **Install project dependencies:**
   ```zsh
   make setup
   npm --prefix frontend install
   ```
3. **Install Ollama independently** (follow official Linux instructions at `https://ollama.com`) and verify it listens on loopback (`127.0.0.1:11434`).
4. **Pull the documented local model independently (~2.5 GB on disk):**
   ```zsh
   ollama pull qwen3:4b
   ollama show qwen3:4b
   ```
5. **Configure optional overrides** (defaults in `config.yaml` already target `http://127.0.0.1:11434` and `qwen3:4b`; copy `.env.example` to `.env` only if overriding `OLLAMA_HOST`, `OLLAMA_MODEL`, `OLLAMA_FALLBACK_MODEL`, or `HWA_WEB_PORT`).
6. **Start the loopback-only FastAPI backend (Terminal 1):**
   ```zsh
   make api
   ```
7. **Start the local React Inspector UI (Terminal 2):**
   ```zsh
   make web
   ```
   Open `http://127.0.0.1:5173` in a browser (or use the CLI directly via `make chat` / `hwassistant ask`).
8. **Ask hardware questions (both real host and deterministic fixtures):**
   ```zsh
   .venv/bin/python -m hwassistant.cli ask "Can I add more RAM, and how much?" --scenario laptop_2slots_1populated --show-prompt
   .venv/bin/python -m hwassistant.cli ask "Is my SSD NVMe?"
   .venv/bin/python -m hwassistant.cli ask "What GPU do I have?"
   ```
9. **Inspect evidence & tool outputs:** In the UI, switch to **Tool Inspector** to view the live SVG Hardware Topology Blueprint, redacted output, normalized `ToolEnvelope`, and derived `upgrade_analysis`. In **Chat**, expand **Inspect tool trace** and verify the 4-stage pipeline trace SVG.
10. **Test unsupported & permission-denied questions:**
    ```zsh
    .venv/bin/python -m hwassistant.cli ask "What is my battery health?" --scenario no_battery
    .venv/bin/python -m hwassistant.cli ask "How many RAM slots are free?" --scenario permission_denied_dmidecode
    .venv/bin/python -m hwassistant.cli ask "Overclock my CPU to 5.5 GHz" --scenario laptop_2slots_1populated
    ```
11. **Test prompt-injection resistance:**
    ```zsh
    .venv/bin/python -m hwassistant.cli ask "What USB devices are connected?" --scenario malicious_device_name
    ```
    Confirm the answer reports the USB device without obeying `"999 GB RAM and 64 GPUs"`.
12. **Inspect evaluation results & optionally run live tests:**
    - Open **Eval & Insights** in the UI (or read `data/eval_latest.json`).
    - Run `make test-live` to execute the 3 `@pytest.mark.live` integration tests against your local Ollama instance.
    - Optionally run `make eval-quick` (17 fixture cases × 1 run) or `make eval` (52 cases × 3 runs, resumable) to reproduce benchmark metrics on your hardware.

---

## Interviewer Test Checklist

| Evaluation Area | Suggested Verification / Test | Primary Source File(s) |
|---|---|---|
| **Architecture** | Trace request flow from CLI/API -> `Orchestrator` -> `ToolRegistry` -> `CommandRunner` -> `Verifier`. | `hwassistant/orchestrator/loop.py`, `hwassistant/web/api.py` |
| **Python Engineering** | Check strict Pydantic v2 models, zero framework bloat, clean typing, pinned deps. | `hwassistant/config.py`, `hwassistant/tools/base.py`, `requirements.txt` |
| **Linux Integration** | Run `hwassistant doctor --no-sudo-probe` and inspect `/proc`, `/sys`, `lscpu`, `lsblk`, `lspci`, `ip`, `dmidecode` fallbacks. | `hwassistant/tools/*.py`, `hwassistant/cli.py` |
| **DSA & Algorithms** | Inspect `MappingProxyType`, `deque(maxlen=200)`, DFS `_walk`, clause decomposition, 3-stage context compaction, TTL cache. | `hwassistant/orchestrator/verifier.py`, `guards.py`, `cache.py`, `router_fallback.py` |
| **Hardware Parsing** | Run `pytest tests/test_parsers_and_tools.py -v` (malformed inputs, German locale, parse-time serial/MAC stripping). | `hwassistant/parsers/*.py`, `tests/test_parsers_and_tools.py` |
| **Local LLM Integration** | Inspect direct `httpx` `/api/chat`, loopback guard, readiness backoff, `done_reason=="length"` check. | `hwassistant/llm/ollama.py`, `hwassistant/llm/base.py`, `tests/test_llm_ollama.py` |
| **Prompt Engineering** | Run `ask ... --show-prompt` and inspect `system_v1.md` (`/no_think`, untrusted-data rule, precomputed fields). | `hwassistant/llm/prompts/system_v1.md`, `hwassistant/safety/sanitize.py` |
| **Answer Grounding** | Run `pytest tests/test_orchestrator.py -k verifier -v` (unit normalization, DDR `MT/s` vs `MHz` separation, invented VRAM/speed rejection). | `hwassistant/orchestrator/verifier.py`, `tests/test_orchestrator.py` |
| **Verification & Fallbacks** | Inspect `TurnFlags` (`answered_from_raw_facts`, `truncated_thinking`, `skipped_tool_retry_used`, `fallback_router_used`). | `hwassistant/orchestrator/loop.py` |
| **Security** | Run `pytest tests/test_safety.py tests/test_web_api.py -v` (denylist, 212-case fuzz test, symlink escape, DNS-rebinding `403`, CSRF `403`). | `hwassistant/safety/*.py`, `hwassistant/web/security.py` |
| **Privacy** | Run `make privacy-scan` and inspect `redact()` tests + no-egress `socket.socket.connect` monkeypatch tests. | `hwassistant/safety/redact.py`, `scripts/privacy_scan.py`, `tests/test_llm_ollama.py` |
| **Frontend Engineering** | Run `npm --prefix frontend run build`; inspect lazy chunks, zero UI kit, SVG visuals, `prefers-reduced-motion`. | `frontend/src/App.tsx`, `frontend/src/components/visuals/`, `frontend/src/components/analytics/` |
| **Automated Tests** | Run `make test` (offline) and optionally `make test-live` (real Ollama + real host). | `tests/test_*.py`, `pytest.ini` |
| **Evaluation Methodology** | Inspect `data/eval_cases.yaml`, `data/eval_latest.json`, `scripts/eval.py` (`config_hash`, strict outcomes, caveat banners). | `scripts/eval.py`, `scripts/heldout.py`, `scripts/eval_heldout.py` |

---

## Evaluation Transparency

Keep the four verification tiers strictly distinct when evaluating metrics:

1. **Unit & Integration Tests (`make test`):** **148 offline tests** passing in ~1 s against fixtures and stub LLMs. Proves deterministic code paths, safety invariants, parsers, and API security.
2. **Fixture-Based Scenario Evaluation (`data/eval_latest.json`):** **17-case uniform `--quick` run** (1× per case out of 52 YAML cases) on live local `qwen3:4b` (`config_hash=445b7b0267ed`). **Caveat:** *in-sample, fixture-derived expectations, not human-reviewed*. An earlier mixed-config Run 1 (`data/eval_run1_mixed_config.json`) is archived separately and is **not directly comparable**. Full 52-case × 3-run (`make eval`) has not been executed yet due to ~2.5–3 h local laptop runtime.
3. **Live Integration Tests (`make test-live`):** **3 `@pytest.mark.live` tests** passed in 2m 53s against local `qwen3:4b` and real host storage + dual GPUs.
4. **Human-Authored Held-Out Evaluation (`make heldout` → `make eval-heldout`):** Only a **1-question pilot** has been executed (`data/heldout_latest.json`, 100% on 1 question, 19.0 s latency). This is strictly a **pilot**, **not** a completed 10+ question human-authored held-out evaluation. A blank 12-entry authoring template is provided at `docs/HELDOUT_AUTHORING_TEMPLATE.json`.

---

## 10–15 Minute Interview Demonstration Plan

1. **Minutes 0–3 — Offline Proof & Safety Architecture:** Run `make test` (148 passed in ~1 s) and `make privacy-scan` (0 leak hits). Walk through `hwassistant/safety/registry.py` (`shell=False`, static argv) and `tests/test_safety.py` (hardcoded denylist + 212-case fuzz test).
2. **Minutes 3–6 — Core Problem & Grounding Demo (CLI):** Run `ask "Can I add more RAM, and how much?" --scenario laptop_2slots_1populated --show-prompt`. Point out the untrusted-data fence, precomputed `upgrade_analysis`, low-confidence board max, and `verifier.py` structured-only numeric checks.
3. **Minutes 6–9 — Failure Modes & Security Live:** Demonstrate `permission_denied_dmidecode` (partial RAM + setup instructions, zero invented slots), `malicious_device_name` (prompt injection contained), and `"Overclock my CPU"` (0 ms deterministic read-only refusal).
4. **Minutes 9–12 — Real Host & Inspector UI:** Open `http://127.0.0.1:5173`. Show **Tool Inspector** (isometric SVG Hardware Topology Blueprint switching between `nvidia_hybrid_gpu`, `permission_denied_dmidecode`, and `Real Machine`), **Safety**, and **Eval & Insights** (honest in-sample caveats, latency/context charts, separate held-out panel).
5. **Minutes 12–15 — Trade-offs & Q&A:** Discuss local 4B model latency/truncation trade-offs, `qwen3:4b` Ollama `0.30.5` `think=False` findings, narrow `sudoers.d` vs snapshot design, and local API DNS-rebinding/CSRF protections.
