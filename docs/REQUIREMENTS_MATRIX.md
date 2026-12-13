# Requirements Traceability Matrix

Every requirement maps to concrete code, automated tests, and demo steps. Updated after each build step.

| Requirement | Implemented by | Proven by | Status |
|---|---|---|---|
| Chat interface | `hwassistant/cli.py` (`chat`, `ask`), local web UI (`frontend/`) | CLI tests, demo script | Planned (Steps 7, 9) |
| LLM calls tools, no guessing | Typed tool registry + orchestrator loop + skipped-tool guard | Stub-LLM tests, live smoke test, eval tool-selection accuracy | Planned (Steps 3, 5, 6, 8) |
| Parse and normalise output | Per-tool parsers (`hwassistant/parsers/`) into envelope schema (`hwassistant/tools/base.py`, 10 typed tools) | `tests/test_parsers_and_tools.py` across 11 scenarios + malformed-input tests | Done (Step 3) |
| Follow-ups | History + result cache (`hwassistant/orchestrator/cache.py`) + topic carry-over | Follow-up eval cases + orchestrator tests | Planned (Steps 6, 8) |
| Safety: read-only, allow-listed, no arbitrary shell | Static argv registry (`hwassistant/safety/registry.py`), `shell=False` (`runner.py`), arg enums & file-read allow-list (`allowlist.py`) | `tests/test_safety.py` (allow-list, independent denylist, symlink escape, fuzz test, blocked-attempt log) | Done (Step 2) |
| Permissions (root data) | `sudo -n` on one exact argv (`dmidecode_memory_sudo`), `--dmidecode-file` snapshot, graceful `permission_denied`, `docs/sudoers.d/hwassistant.example` | `tests/test_safety.py` (sudo denied + snapshot), permission fixtures, `doctor` output | In progress (Step 2 runner done; tools & docs next) |
| Accuracy / "I don't know" | Envelope status, grounding verifier, abstention policy, raw-facts fallback | Eval abstention and hallucinated-number metrics | Planned (Steps 6, 8) |
| Portability | Fallback chains (`lscpu`->`/proc/cpuinfo`, `lspci`->`/sys/class/drm`, `ip`->`/sys/class/net`), `missing_tool` handling, 11 scenario fixtures, `scripts/capture_fixture.py`, `doctor` | `tests/test_parsers_and_tools.py` scenario matrix tests | In progress (Step 3 tools/fixtures done; `doctor` in Step 7) |
| Privacy | Loopback-only LLM (`hwassistant/llm/ollama.py`), no-egress socket test (`tests/test_llm_ollama.py`), `redact()` (`hwassistant/safety/redact.py`), untrusted-data wrapping (`sanitize.py`), `scripts/privacy_scan.py` | `tests/test_llm_ollama.py` (egress + loopback), `tests/test_hygiene_and_analysis.py`, `make privacy-scan` (0 hits) | Done (Steps 4–5) |
