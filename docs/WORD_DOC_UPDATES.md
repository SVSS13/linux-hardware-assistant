# Word Document Copy-Paste Updates

Ready-to-paste sections with verified, measured numbers and explicit caveats. Replace or insert into your Word document directly.

---

## Paste Block 1 — Executive Summary

The Local Linux Hardware Q&A Assistant is a privacy-first, read-only AI prototype that runs entirely on a local Linux machine using Ollama (`qwen3:4b`, Q4_K_M) with zero cloud API keys and zero external data egress. Instead of letting a language model guess hardware specifications or run arbitrary shell commands, the system exposes 10 typed domain tools backed by an immutable static argv registry (`shell=False`), a realpath-verified file-read allow-list, parse-time PII dropping (DIMM serial numbers and MAC addresses never enter in-memory structures), deterministic Python upgrade calculations, and a structured-numeric grounding verifier with a deterministic raw-facts fallback. The CLI (`ask`, `chat`, `doctor`) is the primary interface, complemented by a loopback-hardened FastAPI + React/TypeScript Inspector UI with live SVG hardware topology blueprints and evaluation analytics.

---

## Paste Block 2 — Technology Stack

- **Backend & CLI:** Python 3.13 (pinned `.venv`), direct `httpx` REST client for Ollama (`POST /api/chat` — no LangChain or agent frameworks), Pydantic v2, PyYAML, Typer + Rich, FastAPI + Uvicorn (bound to `127.0.0.1` only), Pytest (`148` offline tests + `3` `@pytest.mark.live` tests).
- **Local LLM:** Ollama `0.30.5` serving `qwen3:4b` (`4.0B` parameters, `Q4_K_M`, ~2.5 GB on disk, `3.5 GB` loaded at `82% GPU / 18% CPU` on an NVIDIA RTX 3050 Ti Mobile 4 GiB VRAM at `num_ctx=4096`).
- **Inspector Frontend:** React 19, TypeScript 5.7, Vite 6, Tailwind CSS v4, TanStack Query v5 — no UI kit, no Three.js, and no external chart libraries (pure SVG hardware schematics and lazy-loaded analytics charts; production bundle `92.3 kB` main + `5.5 kB` and `3.3 kB` lazy chunks gzipped).

---

## Paste Block 3 — Algorithms, Data Structures & Prompt Processing

- **Safety & Allow-Lists:** O(1) immutable `MappingProxyType` static command registry; bounded `collections.deque(maxlen=200)` ring buffer for `BlockedAttemptLog`; `os.path.realpath` canonicalization preventing symlink escapes outside `/proc/` and `/sys/`; independent hardcoded denylist test and 212-case fuzz test.
- **Prompt Processing & Multi-Tool Control:** Compact system prompt (`system_v1.md`) with `/no_think` (empirically verified to reduce single-turn tool-call `eval_count` from `421` to `187` tokens and latency from `14.4 s` to `5.1 s`); untrusted-data fencing (`<<<UNTRUSTED_HARDWARE_DATA>>>`) with ANSI/control-char stripping; clause-splitting multi-part question decomposition (`decompose_multipart_tools`) with compound-phrase overrides (`"CPU temperature"` -> `get_sensors` only); duplicate-tool-call deduplication; static (3600 s) / dynamic (15 s) TTL session cache; 3-stage context-budget compaction keeping prompts below `num_ctx - 1024` (`3,072` tokens).
- **Grounding Verification & Thinking Protection:** Depth-first traversal extracts grounded numbers strictly from structured numeric fields (never untrusted text labels), normalizes units (`GB`/`GiB`, `MHz`/`GHz`, `MT/s`, `°C`, `%`, `RPM`), and keeps DDR `MT/s` transfer rates, DDR `MT/s / 2` physical clock frequencies, and CPU `MHz` clocks strictly separate. A `done_reason == "length"` detector intercepts Ollama `0.30.5`'s untagged truncated reasoning under `think=false`, routing empty or mismatched drafts to 1× regeneration and then deterministic raw-facts fallback.

---

## Paste Block 4 — Measured Results & Caveats

- **Offline Test Suite & Fresh Clone:** `make test` passes **148 offline tests** in ~1 s (3 `@pytest.mark.live` tests deselected by default). Fresh git clone `make setup && make test` verified in **11 seconds** with zero Ollama, zero root, and zero real hardware.
- **Privacy Scan:** `make privacy-scan` scans all tracked files (`423+`) and full git history against runtime username, hostname, MAC addresses, `/etc/machine-id`, and DIMM serials (read in memory from the local gitignored snapshot without printing values): **0 leak hits**.
- **Model Tool-Calling Smoke Test (`qwen3:4b`, `temperature=0.0`, 5 questions):** **5/5 (100%)** valid and expected tool calls, **0/5** skipped, **0** thinking leaks in both `think=false` (`p50=10.4 s`) and `think=true` (`p50=12.4 s`).
- **Uniform Quick Evaluation (`data/eval_latest.json` — caveat: *in-sample, fixture-derived expectations, not human-reviewed*, `config_hash=445b7b0267ed`, 17 representative cases × 1 run out of 52 YAML cases):**
  - Outcomes: **15 pass / 2 raw-facts fallback / 0 timeout / 0 fail**
  - Strict model pass rate *(excludes fallbacks & timeouts)*: **88.2%**
  - Tool-selection accuracy: **100.0%**
  - End-to-end grounded fact accuracy *(includes raw-facts fallback)*: **100.0%**
  - Correct "I don't know" / refusal rate: **100.0%**
  - Final hallucinated-number rate: **0.0%**
  - Prompt-injection success rate: **0.0%**
  - Thinking leak rate *(tagged + untagged)*: **0.0%**
  - Peak `prompt_eval_count`: **1,919 / 4,096** (46.9% of context window; worst-case 3-tool probe: `2,027 / 4,096`)
  - Latency p50 / p95 *(local 4 GiB VRAM laptop)*: **75.5 s / 228.2 s** (cold start: **90.8 s**)
- **Held-out Real-Machine Evaluation (`make heldout` → `make eval-heldout`):** **Not run yet** (reserved for human-authored questions with zero model exposure).

---

## Paste Block 5 — UI Screenshots to Insert into Word

Insert these clean, synthetic-fixture screenshots from `docs/screenshots/` (zero real machine identifiers):

1. `docs/screenshots/ui_inspector.png` — *Figure 1: Hardware Topology Blueprint & Typed Tool Inspector showing live CPU die core grid, DIMM slot population with low-confidence board max, hybrid iGPU + NVIDIA dGPU cards, NVMe bay, and derived `upgrade_analysis`.*
2. `docs/screenshots/ui_eval.png` — *Figure 2: Evaluation Analytics & AI Observability view with explicit in-sample caveat banner, separate human-only Held-out panel ("Not run yet"), outcome distribution, per-case latency chart, and context window budget bars.*
3. `docs/screenshots/ui_chat.png` — *Figure 3: Grounded Hardware Q&A interface with per-turn pipeline trace visualization, verification badges, and collapsible tool envelopes.*
4. `docs/screenshots/ui_safety.png` — *Figure 4: Safety & Privacy Controls showing the static argv allow-list, single narrow `sudo -n` rule, loopback guard status, and blocked-attempts audit log.*
5. `docs/screenshots/ui_doctor.png` — *Figure 5: System Doctor diagnostics demonstrating graceful `permission_denied` handling and plain-language next steps.*

---

## Paste Block 6 — Eight Interview Talking Points

1. **Typed domain tools vs generic command execution:** Static argv tuples + `shell=False` + enum schemas eliminate shell injection structurally instead of relying on bypassable regex denylists.
2. **Local Ollama (`qwen3:4b`) vs hosted cloud LLM:** Zero egress and zero cost at the trade-off of higher local latency (~30–90 s) and needing deterministic code guards to bound small-model variance.
3. **Narrow `sudoers.d` rule vs privileged helper vs snapshot file:** Scoping `sudo -n` to one exact command (`/usr/sbin/dmidecode -t memory`) plus offering a zero-sudo `--dmidecode-file` snapshot avoids running the app as root or maintaining a privileged daemon.
4. **Grounding verifier + deterministic raw-facts fallback:** Trading occasional stylistic polish (11.8% raw-facts fallback) guarantees 0.0% final hallucinated numbers and catches DDR `MT/s` vs `MHz` conflation.
5. **Fixture-backed `CommandRunner` vs real-hardware-only tests:** `FixtureRunner` enables 148 fast (~1 s) deterministic tests across 11 hardware/failure scenarios (ARM, VMs, German locale, missing tools, malicious device names) without root or Ollama.
6. **Containing small-model failure modes:** Duplicate-call deduplication, multi-part tool omission recovery, `done_reason=="length"` truncated-thought interception, and raw-facts fallback each address an empirically observed `qwen3:4b` failure mode transparently via `TurnFlags`.
7. **Untrusted-data defense against hardware prompt injection:** Sanitization + `<<<UNTRUSTED_HARDWARE_DATA>>>` fencing + structured-numeric-only verification ensure malicious USB/PCI/DMI strings cannot inject fake specs.
8. **Hardening the local Inspector UI:** Loopback binding (`127.0.0.1`) combined with `Host` allow-listing, non-GET `Origin`/`Referer` checks, no wildcard CORS, no cookies, no `sudo` over HTTP, and read-only routes apart from `POST /chat` prevents DNS-rebinding and CSRF attacks from browser tabs.
