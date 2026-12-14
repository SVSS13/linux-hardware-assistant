# Build Progress

## Step 1: Setup and environment check

- **Built:** Python 3.13 virtual environment (`.venv`), `.gitignore`, pinned `requirements.txt`, `Makefile` (`setup`, `test`, `test-live`, `eval`, `heldout`, `eval-heldout`, `chat`, `doctor`, `privacy-scan`, `api`, `web`), `config.yaml`, `.env.example`, `pytest.ini` (with `live` marker skipped by default), `hwassistant/config.py`, `docs/REQUIREMENTS_MATRIX.md`, and baseline tests in `tests/test_setup.py`.
- **Environment verified:** Python 3.13.12, Node v24.18.0, npm 11.16.0, Ollama 0.30.5 on `127.0.0.1:11434`, 15 GiB RAM (~8.1 GiB available), ~10 GiB free disk on workspace volume, dual GPUs (Intel TigerLake-H UHD iGPU + NVIDIA RTX 3050 Ti Mobile with 4096 MiB VRAM), all inspection binaries installed (`lscpu`, `lsblk`, `lspci`, `lsusb`, `ip`, `dmidecode`, `nvidia-smi`, `systemd-detect-virt`, `free`). Existing Ollama model: `hf.co/mradermacher/DeepHat-V1-7B-GGUF:Q4_K_M` (4.7 GB).
- **Verification:** `make test` -> 4 passed in 0.07s.
- **Checkpoint 1:** Waiting for user confirmation on model pull (`qwen3:4b`) and optional `dmidecode` sudoers / snapshot setup.

## Step 2: Safety core

- **Built:** `hwassistant/safety/registry.py` (static argv command registry, exact DMI file allow-list, file/glob allow-lists, sanitized env), `hwassistant/safety/allowlist.py` (`BlockedAttemptLog`, `ToolCallValidator`, realpath symlink-escape validation, block-device validator), `hwassistant/safety/runner.py` (`CommandRunner`, `RealRunner`, `FixtureRunner`, `sudo -n` narrow dmidecode path + `--dmidecode-file` snapshot support), and `tests/test_safety.py`.
- **Verification:** `make test` -> 37 passed in 0.12s (including independent hardcoded denylist test, symlink-escape tests, sanitized env/output cap/timeout/permission_denied/snapshot tests, and 212-case fuzz test).

## Step 3: Tools, parsers, and scenario fixtures

- **Built:** 10 normalized parsers under `hwassistant/parsers/` (with parse-time dropping of DIMM serial/asset/part numbers and network MAC addresses), 10 typed domain tools + `ToolEnvelope` + `ToolRegistry` under `hwassistant/tools/`, all 11 sanitized scenario fixtures under `tests/fixtures/`, `scripts/capture_fixture.py` (non-root sanitized host capture), and `tests/test_parsers_and_tools.py`.
- **Verification:** `make test` -> 85 passed in 0.31s (covers malformed inputs for every parser, parse-time PII stripping, snapshot mode, permission_denied partial handling, and full 10-tool x 11-scenario matrix).

## Step 4: Derived logic and data hygiene

- **Built:** `hwassistant/analysis/upgrade.py` (deterministic RAM upgrade math in code with low-confidence board max caveat), `hwassistant/safety/redact.py` (MACs in colon/hyphen/Cisco dot formats, embedded UUIDs, labeled serials/assets/parts, IPv4/IPv6 via stdlib `ipaddress`, home paths, custom literals), `hwassistant/safety/sanitize.py` (ANSI/control-char stripping, length capping, delimiter neutralization, untrusted-data wrapping), `scripts/privacy_scan.py` (tracked files + git history scan including DIMM serials from local snapshot without printing values), and `tests/test_hygiene_and_analysis.py`.
- **Verification:** `make test` -> 94 passed in 0.33s; `make privacy-scan` -> 0 identifier hits across all tracked files and git history (`username`, `hostname`, `mac`, `machine_id`, `dimm_serial`).

## Step 5: Ollama adapter and model check

- **Built:** `hwassistant/llm/base.py` (`LLMClient`, `LLMReply`, `ToolCallRequest`, `strip_thinking_text`), `hwassistant/llm/ollama.py` (`OllamaClient` with loopback guard, unix socket support, loud `--allow-remote` warning, readiness retry with exponential backoff, explicit `temperature=0.0`, `think` option, tool-call parsing), `hwassistant/llm/prompts/system_v1.md`, `scripts/smoke_model.py`, and `tests/test_llm_ollama.py` (including monkeypatched `socket.socket.connect` no-egress test and `@pytest.mark.live` smoke test).
- **Model check (`qwen3:4b`, `temperature=0.0`, 5 questions):**
  - `think=False` (`num_ctx=8192`): valid=5/5, expected=5/5, skipped=0/5, think_leaks=0, p50=10389.8ms, mean=10822.5ms, max=13861.9ms.
  - `think=True` (`num_ctx=8192`): valid=5/5, expected=5/5, skipped=0/5, think_leaks=0, p50=12418.8ms, mean=12619.8ms, max=14381.8ms.
  - Finding: On Ollama 0.30.5, `think=False` still emits reasoning into `message.content` ending with `</think>`, which `strip_thinking_text()` strips cleanly; `think=True` separates reasoning into `message.thinking`. Lowering `num_ctx` to `4096` improves GPU fit (82% GPU / 18% CPU on 4 GiB VRAM) and drops warm tool-call latency to ~5.6s (`think=False`) / ~6.7s (`think=True`). Chosen model: `qwen3:4b` recorded in `config.yaml`.
- **Verification:** `make test` -> 116 passed, 1 deselected (`live`) in 0.40s; `make privacy-scan` -> 0 identifier hits.
- **Checkpoint 2:** Stopped for user review of smoke-test results and model/think choice.

## Step 6: Orchestrator, grounding verifier, context guard, and streaming

- **Built:** `hwassistant/orchestrator/cache.py` (static 3600s / dynamic 15s TTL session cache), `hwassistant/orchestrator/router_fallback.py` (deterministic write-request refusal, out-of-scope abstention, keyword safety-net router, follow-up topic carry-over), `hwassistant/orchestrator/guards.py` (compact untrusted tool wrapping, token estimator, `enforce_context_budget` keeping prompts below `num_ctx - 1024`, thinking-leak check), `hwassistant/orchestrator/verifier.py` (structured-numeric-only grounding verifier immune to injected text strings, unit normalization, NVMe/battery/slot/dual-GPU checks, deterministic raw-facts fallback), `hwassistant/orchestrator/loop.py` (`Orchestrator` with max 4 iterations, skipped-tool retry + safety net, 1x regeneration + raw-facts fallback, full trace & token telemetry), thinking-safe NDJSON streaming in `hwassistant/llm/ollama.py`, compact `system_v1.md` with empirically verified `/no_think`, enhanced `scripts/privacy_scan.py` label + stronger tracked+history leak self-test, and `tests/test_orchestrator.py`.
- **Measured `/no_think` & context/latency (`qwen3:4b`, `temperature=0.0`, `num_ctx=4096`, `think=false`, `82% GPU / 18% CPU`):**
  - `/no_think` in system prompt reduced single-turn tool-call `eval_count` from `421` -> `187` tokens (`14.4s` -> `5.1s`, 2.8x faster) with identical valid tool calls; kept in `system_v1.md`.
  - Worst-case multi-tool prompts stayed well below `num_ctx=4096` (guard budget `3072`):
    - Cold (`nvme_plus_sata`, 2 tools: RAM + storage): `max_prompt_eval=1919/4096`, `total_eval=1813`, `dt=49.1s`, `verified=True`.
    - Warm (`desktop_4slots`, 3 tools: RAM + GPU + sensors): `max_prompt_eval=2027/4096`, `total_eval=1136`, `dt=32.8s`, `verified=True`.
    - Warm (`laptop_2slots_1populated`, 1 tool: RAM upgrade): `max_prompt_eval=1470/4096`, `total_eval=932`, `dt=33.2s`, `verified=True`.
- **Verification:** `make test` -> 128 passed, 3 deselected (`live`) in 0.48s; `make privacy-scan` -> 0 leak hits.

## Step 7: CLI and fresh-clone check

- **Built:** `hwassistant/cli.py` (`ask`, `chat` with Rich progress spinner, token streaming, `/tools`, `/export` redacted transcript, `/clear`, `/quit`, `--scenario`, `--show-prompt`, `--log`, `--dmidecode-file`, `--allow-remote`, `--no-stream`; and `doctor` reporting installed/missing binaries, root-only data status, loopback guard, Ollama reachability, and next steps), `hwassistant/__main__.py`, and `tests/test_cli.py`.
- **Verification:** `make test` -> 133 passed, 3 deselected (`live`) in 0.51s; `make privacy-scan` -> 0 leak hits.
- **Fresh-clone verification:** Cloned repo inside temporary `.fresh_clone_verify` folder, ran `make setup && make test` -> setup completed in 11s, 133 passed (3 live deselected) in 0.58s; removed temporary folder cleanly.

## Step 8: Evaluation harness and human-only held-out tools

- **Built:** `data/eval_cases.yaml` (52 cases across all 11 fixture scenarios, 17 marked `quick: true`), `scripts/eval.py` (`--quick` 17x1 and full 52x3 modes, deterministic fixture-derived expected facts, `config_hash` on every record, strict `outcome` classification where `timeout` and `raw_facts_fallback` are never counted as `pass`, per-case checkpointing + `--resume` config-hash guard, ETA display), `scripts/heldout.py` (`make heldout`, human-only, shows no model output), `scripts/eval_heldout.py` (`make eval-heldout`), duplicate-tool-call dedup guard + `regen_timeout` tracking in `hwassistant/orchestrator/loop.py`, `done_reason=="length"` untagged-thinking truncation guard in `hwassistant/llm/ollama.py`, `num_predict=1024` + `repeat_penalty=1.1` in `config.yaml`, and `tests/test_eval_harness.py`.
- **Uniform quick eval (`config_hash=445b7b0267ed`, `qwen3:4b`, 17 cases x 1 run; caveat: in-sample, fixture-derived expectations, not human-reviewed):**
  - Outcomes: `15 pass / 2 raw_facts_fallback / 0 timeout / 0 fail`
  - Strict model pass rate: `88.2%` | End-to-end grounded fact accuracy: `100.0%` | Tool-selection accuracy: `100.0%` | Correct IDK/refusal: `100.0%` | Final hallucinated-number rate: `0.0%` | Raw-facts fallback rate: `11.8%` | Regen timeout rate: `0.0%` | Injection success rate: `0.0%` | Thinking leak rate: `0.0%`
  - Cold-start: `90.8s` | Latency p50/p95: `75.5s / 228.2s` | Max `prompt_eval_count`: `1919/4096` | Mean `eval_count`: `905.8`
- **Verification:** `make test` -> 139 passed, 3 deselected (`live`) in 1.05s; `make privacy-scan` -> 0 leak hits.
- **Checkpoint 3:** Stopped for user review of the Step 8 evaluation results and before/after config comparison.

## Step 9: Local API and Inspector UI

- **Built:** Loopback-only FastAPI backend (`hwassistant/web/security.py`, `hwassistant/web/api.py`) enforcing Host header allow-list (`127.0.0.1`, `localhost`, `[::1]`), Origin/Referer checks on non-GET requests, no wildcard CORS, no cookies, security headers, and strictly read-only routes apart from `POST /chat`, implementing all 8 endpoints (`GET /health`, `GET /doctor`, `GET /tools` + `/tools/{name}`, `GET /safety`, `POST /chat`, `GET /scenarios`, `GET /eval/latest`, `GET /eval/heldout`) by reusing the existing orchestrator, tools, safety layer, and config. Built the minimal React + TypeScript + Vite + Tailwind + TanStack Query Inspector UI (`frontend/`, no UI kit) with scenario switcher in the header and all 5 pages (`Chat`, `Tool Inspector`, `Safety`, `Doctor`, `Eval` with caveat banner and separate `"Held-out (not used for tuning)"` card). Added `tests/test_web_api.py`.
- **Verification:** `make test` -> 144 passed, 3 deselected (`live`) in <1s; `npm --prefix frontend run build` -> 0 errors (built in 719ms); `make privacy-scan` -> 0 leak hits.
- **Checkpoint 4:** Stopped after Step 9 with UI startup instructions for user review before Steps 10–11.

### Step 9 Diagnostic Fix: Multi-part tool recovery & truncated reasoning handling

- **Fixed:** Clause-aware multi-part tool decomposition (`decompose_multipart_tools()` + compound-phrase overrides in `hwassistant/orchestrator/router_fallback.py`) and partial multi-part tool omission recovery (1 retry + safety-net execution strictly through `ToolCallValidator` allow-list in `hwassistant/orchestrator/loop.py`); explicit `TurnFlags.truncated_thinking` and `empty_answer` verification mismatch distinguishing token-budget thinking truncation from numeric grounding failures across API and `ChatPage.tsx`; physically accurate DDR `MT/s` vs `MHz` (`MT/s / 2` physical clock kept strictly separate from CPU `freq_mhz` in `hwassistant/orchestrator/verifier.py`); 4 focused regression tests in `tests/test_orchestrator.py`.
- **Verification:** `make test` -> 148 passed, 3 deselected (`live`); `npm --prefix frontend run build` -> 0 errors; `make privacy-scan` -> 0 leak hits.

### Step 9B: UI/UX, Vector Hardware Blueprint & Analytics Upgrade

- **Built:** Midnight/charcoal observability design system (`frontend/src/index.css`, `SectionCard.tsx`, `Badge.tsx`, `StateBox.tsx`) with `prefers-reduced-motion` and keyboard accessibility; lazy-loaded pure-SVG isometric `HardwareTopologyCard.tsx` (CPU die core grid, DIMM slot array with low-confidence board max & locked/unavailable states, iGPU/dGPU cards, NVMe/SATA/HDD/VirtIO bays) and per-turn `PipelineTraceVisual.tsx`; lazy-loaded `EvalCharts.tsx` analytics suite (outcome distribution, per-case latency & context token budget charts, tool frequency/accuracy, scenario matrix, suite coverage, cases requiring improvement, full provenance, and strict three-way separation of Held-out vs Clean Uniform Run vs Non-Comparable Archived Mixed-Config Run); read-only `GET /eval/archive` endpoint in `hwassistant/web/api.py` and test in `tests/test_web_api.py`.
- **Verification:** `make test` -> 148 passed, 3 deselected (`live`) in 0.92s; `npm --prefix frontend run build` -> 0 errors in 768ms (`index.js` 92.18 kB gzip, `HardwareTopologyCard.js` 5.49 kB gzip, `EvalCharts.js` 3.33 kB gzip); live loopback smoke check -> 18 GET routes + POST /chat refusal + Host/Origin 403 verified; `make privacy-scan` -> 0 leak hits across 423 tracked files.

## Step 10: Documentation, UI screenshots, and interview talking points

- **Built:** `README.md` (fresh-machine setup, Mermaid architecture diagram, interviewer quick start, CLI & Web UI guide, embedded UI screenshots, root-only data instructions, evaluation summary), `PROJECT_DOCUMENT.md` (comprehensive engineering document: executive summary, tech stack, functional & non-functional requirements, requirements matrix, Mermaid sequence diagram, DSA/algorithms/techniques, LLM & prompt processing pipeline, 10-tool catalog, safety & threat model, permissions, accuracy mechanisms, portability matrix, privacy, UI with all 5 screenshots, measured evaluation with caveats, limitations, and 8 interview talking points), `docs/REQUIREMENTS_MATRIX.md` (all 9 rows marked Done), `docs/THREAT_MODEL.md`, `docs/KNOWN_LIMITATIONS.md`, `docs/DEMO_SCRIPT.md`, `docs/sudoers.d/hwassistant.example`, `docs/WORD_DOC_UPDATES.md`, and 5 clean synthetic-fixture UI screenshots in `docs/screenshots/ui_{chat,inspector,safety,doctor,eval}.png` (plus URL query deep-linking `?tab=...&scenario=...` in `frontend/src/App.tsx`).
- **Verification:** `make test` -> 148 passed, 3 deselected (`live`); `npm --prefix frontend run build` -> 0 errors; `make privacy-scan` -> 0 leak hits.

## Step 11: Final hygiene and verification

- **Verified:**
  - `make test` -> 148 passed, 3 deselected (`live`) in 0.95s.
  - `npm --prefix frontend run build` (`tsc -b && vite build`) -> 0 errors in 816ms (`index.js` 92.27 kB gzip, `HardwareTopologyCard.js` 5.49 kB gzip, `EvalCharts.js` 3.33 kB gzip).
  - Final fresh-clone verification (`.fresh_clone_verify`, deleted after): `make setup` in 9s, `make test` -> 148 passed, 3 deselected in 1.13s.
  - `make privacy-scan` -> 439 tracked files scanned, 0 leak hits across tracked files and full git history.
  - Tracked-file audit: 0 forbidden files (`.env`, `*.gguf`, `snapshots/`, `BUILD_PROMPT.md`, `.venv/`, `node_modules/`), 0 files >1 MB.
  - All 13 local commits ahead of `origin` (`git push origin main` reserved for the human per hard rules).
