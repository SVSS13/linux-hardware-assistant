# Requirements Traceability Matrix

Every requirement maps to concrete code, automated tests, and demo steps. Updated after each build step.

| Requirement | Implemented by | Proven by | Status |
|---|---|---|---|
| Chat interface | `hwassistant/cli.py` (`chat`, `ask`), local web UI (`frontend/`) | CLI tests, demo script | Planned (Steps 7, 9) |
| LLM calls tools, no guessing | Typed tool registry (`hwassistant/tools/`) + orchestrator loop (`hwassistant/orchestrator/loop.py`) + skipped-tool guard & keyword safety net (`guards.py`, `router_fallback.py`) | `tests/test_orchestrator.py` (stub-LLM + `@pytest.mark.live`), `scripts/smoke_model.py`, eval tool-selection accuracy | Done (Step 6; eval in Step 8) |
| Parse and normalise output | Per-tool parsers (`hwassistant/parsers/`) into envelope schema (`hwassistant/tools/base.py`, 10 typed tools) | `tests/test_parsers_and_tools.py` across 11 scenarios + malformed-input tests | Done (Step 3) |
| Follow-ups | Session history + static/dynamic TTL result cache (`hwassistant/orchestrator/cache.py`) + referential topic carry-over (`router_fallback.py`) | `tests/test_orchestrator.py` follow-up cache tests + follow-up eval cases | Done (Step 6; eval in Step 8) |
| Safety: read-only, allow-listed, no arbitrary shell | Static argv registry (`hwassistant/safety/registry.py`), `shell=False` (`runner.py`), arg enums & file-read allow-list (`allowlist.py`), write-request refusal (`router_fallback.py`) | `tests/test_safety.py`, `tests/test_orchestrator.py` | Done (Steps 2, 6) |
| Permissions (root data) | `sudo -n` on one exact argv (`dmidecode_memory_sudo`), `--dmidecode-file` snapshot, graceful `permission_denied`, verifier slot-invention guard, `docs/sudoers.d/hwassistant.example` | `tests/test_safety.py`, `tests/test_parsers_and_tools.py`, `tests/test_orchestrator.py`, `doctor` output | In progress (core done; `doctor` in Step 7, docs in Step 10) |
| Accuracy / "I don't know" | Envelope status, grounding verifier (`hwassistant/orchestrator/verifier.py`), structured-only numeric extraction, abstention policy, raw-facts fallback, context budget guard (`guards.py`) | `tests/test_orchestrator.py`, eval abstention & hallucinated-number metrics | Done (Step 6; eval in Step 8) |
| Portability | Fallback chains (`lscpu`->`/proc/cpuinfo`, `lspci`->`/sys/class/drm`, `ip`->`/sys/class/net`), `missing_tool` handling, 11 scenario fixtures, `scripts/capture_fixture.py`, `doctor` | `tests/test_parsers_and_tools.py` scenario matrix tests | In progress (Step 3 tools/fixtures done; `doctor` in Step 7) |
| Privacy | Loopback-only LLM (`hwassistant/llm/ollama.py`), no-egress socket test (`tests/test_llm_ollama.py`), `redact()` (`hwassistant/safety/redact.py`), untrusted-data wrapping (`sanitize.py`), `scripts/privacy_scan.py` | `tests/test_llm_ollama.py` (egress + loopback), `tests/test_hygiene_and_analysis.py`, `make privacy-scan` (0 hits) | Done (Steps 4–5) |
