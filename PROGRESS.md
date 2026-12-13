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
