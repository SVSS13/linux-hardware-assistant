# Requirements Traceability Matrix

Every requirement maps to concrete code, automated tests, and demo steps. Updated after each build step.

| Requirement | Implemented by | Proven by | Status |
|---|---|---|---|
| Chat interface | `hwassistant/cli.py` (`chat`, `ask`), local web UI (`frontend/`) | CLI tests, demo script | Planned (Steps 7, 9) |
| LLM calls tools, no guessing | Typed tool registry + orchestrator loop + skipped-tool guard | Stub-LLM tests, live smoke test, eval tool-selection accuracy | Planned (Steps 3, 5, 6, 8) |
| Parse and normalise output | Per-tool parsers (`hwassistant/parsers/`) into envelope schema (`hwassistant/tools/base.py`) | Fixture tests across scenarios + malformed-input tests | Planned (Step 3) |
| Follow-ups | History + result cache (`hwassistant/orchestrator/cache.py`) + topic carry-over | Follow-up eval cases + orchestrator tests | Planned (Steps 6, 8) |
| Safety: read-only, allow-listed, no arbitrary shell | Static argv registry (`hwassistant/safety/registry.py`), `shell=False` (`runner.py`), arg enums & file-read allow-list (`allowlist.py`) | `tests/test_safety.py` (allow-list, independent denylist, symlink escape, fuzz test, blocked-attempt log) | Done (Step 2) |
| Permissions (root data) | `sudo -n` on one exact argv (`dmidecode_memory_sudo`), `--dmidecode-file` snapshot, graceful `permission_denied`, `docs/sudoers.d/hwassistant.example` | `tests/test_safety.py` (sudo denied + snapshot), permission fixtures, `doctor` output | In progress (Step 2 runner done; tools & docs next) |
| Accuracy / "I don't know" | Envelope status, grounding verifier, abstention policy, raw-facts fallback | Eval abstention and hallucinated-number metrics | Planned (Steps 6, 8) |
| Portability | Fallback chains, `missing_tool` handling, scenario fixtures, `doctor` | Scenario matrix tests | Planned (Steps 3, 7) |
| Privacy | Loopback-only LLM, no-egress test, `redact()`, `scripts/privacy_scan.py` | Egress test, redaction tests, scan report | In progress (Step 1: `.gitignore`, `.env.example`, `config.yaml`) |
