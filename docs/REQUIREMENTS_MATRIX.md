# Requirements Traceability Matrix

Every requirement maps to concrete code, automated tests, and demo steps. Updated after each build step.

| Requirement | Implemented by | Proven by | Status |
|---|---|---|---|
| Chat interface | `hwassistant/cli.py` (`chat`, `ask`), local web UI (`frontend/`) | CLI tests, demo script | Planned (Steps 7, 9) |
| LLM calls tools, no guessing | Typed tool registry + orchestrator loop + skipped-tool guard | Stub-LLM tests, live smoke test, eval tool-selection accuracy | Planned (Steps 3, 5, 6, 8) |
| Parse and normalise output | Per-tool parsers (`hwassistant/parsers/`) into envelope schema (`hwassistant/tools/base.py`) | Fixture tests across scenarios + malformed-input tests | Planned (Step 3) |
| Follow-ups | History + result cache (`hwassistant/orchestrator/cache.py`) + topic carry-over | Follow-up eval cases + orchestrator tests | Planned (Steps 6, 8) |
| Safety: read-only, allow-listed, no arbitrary shell | Static argv registry, `shell=False`, arg enums, file-read allow-list (`hwassistant/safety/`) | Allow-list tests, denylist test, fuzz test, blocked-attempt log | Planned (Step 2) |
| Permissions (root data) | `sudo -n` on one exact argv, `docs/sudoers.d/hwassistant.example`, `--dmidecode-file` snapshot, graceful `permission_denied` | Permission fixtures, `doctor` output | Planned (Steps 2, 3, 7, 10) |
| Accuracy / "I don't know" | Envelope status, grounding verifier, abstention policy, raw-facts fallback | Eval abstention and hallucinated-number metrics | Planned (Steps 6, 8) |
| Portability | Fallback chains, `missing_tool` handling, scenario fixtures, `doctor` | Scenario matrix tests | Planned (Steps 3, 7) |
| Privacy | Loopback-only LLM, no-egress test, `redact()`, `scripts/privacy_scan.py` | Egress test, redaction tests, scan report | In progress (Step 1: `.gitignore`, `.env.example`, `config.yaml`) |
