# Project Engineering Document: Local Linux Hardware Q&A Assistant

---

## 1. Executive Summary

The **Local Linux Hardware Q&A Assistant** (`hwassistant`) is a privacy-preserving, read-only AI engineering prototype that runs 100% locally on a Linux laptop using **Ollama (`qwen3:4b`)** and answers natural-language hardware questions by executing an allow-listed registry of typed inspection tools.

Rather than letting an LLM guess specifications or run arbitrary shell commands, the system treats the host machine as the sole source of truth and allocates engineering rigor across three layers:

1. **Safety & Tool Layer (~60%):** Static immutable argv registry (`shell=False`), realpath symlink-escape file allow-list, parse-time PII dropping (DIMM serials and MAC addresses never enter structures), deterministic Python derived math (`upgrade_analysis`), and dual `RealRunner`/`FixtureRunner` portability across 11 sanitized hardware scenarios.
2. **Orchestration & Grounding Layer (~20%):** Direct `httpx` Ollama adapter with loopback guard, bounded 4-iteration tool loop, multi-part tool recovery guard, untrusted-data fencing against hardware prompt injections, structured-numeric grounding verifier (including strict DDR `MT/s` vs `MHz` separation), `done_reason=="length"` truncated-thinking protection, and deterministic raw-facts fallback.
3. **CLI, Local Inspector UI & Evaluation (~20%):** Streaming Typer+Rich CLI (`ask`, `chat`, `doctor`), loopback-hardened FastAPI + React/TypeScript/Tailwind/TanStack Query Inspector UI with SVG hardware topology blueprints and analytics charts, and a 52-case deterministic evaluation harness with `config_hash` provenance and human-only held-out tools.

---

## 2. Technology Stack & Engineering Rationale

| Layer | Technology | Version / Spec | Why Chosen (and What Was Avoided) |
|---|---|---|---|
| **Runtime** | Python | `3.13.12` (venv pinned) | Stable ecosystem support alongside system Python 3.14; pinned transitive `requirements.txt` for reproducible 11 s fresh-clone setup. |
| **Local LLM** | Ollama + `qwen3:4b` | Ollama `0.30.5`, `4.0B` `Q4_K_M` (~2.5 GB disk) | Supports `completion`, `tools`, `thinking`; fits tight disk (<5 GB) and 4 GiB RTX 3050 Ti VRAM (`3.5 GB` loaded, `82% GPU / 18% CPU` at `num_ctx=4096`). Zero cloud API keys, zero budget. |
| **LLM HTTP Client** | `httpx` | `0.29.0` (direct REST `/api/chat`) | **No LangChain or agent frameworks:** ~350-line adapter gives total control over loopback enforcement, `temperature=0.0`, NDJSON streaming, Ollama's `think` quirk, and `--show-prompt` auditability. |
| **Schema & Config** | `pydantic` v2 + `PyYAML` | `2.14.4` / `6.0.4` | Strict typed `ToolEnvelope`, `TurnResult`, `BlockedAttempt`, and `AppConfig` validation. |
| **Primary Interface (CLI)** | `typer` + `rich` | `0.29.3` / `15.0.0` | Live progress spinners, thinking-safe answer streaming, slash commands (`/tools`, `/export`, `/clear`, `/quit`), `--scenario` offline demos, and formatted `doctor` tables. |
| **Local Web API** | `fastapi` + `uvicorn` | `0.168.0` / `0.56.0` | Loopback-only (`127.0.0.1:8765`), custom `LoopbackSecurityMiddleware` (Host/Origin/Referer checks, no wildcard CORS, no cookies, no OpenAPI docs), reuses core orchestrator and tools directly. |
| **Inspector Frontend** | React + TypeScript + Vite + Tailwind + TanStack Query | React 19, TS 5.7, Vite 6, Tailwind v4, RQ v5 | **No UI kit, no Three.js, no heavy chart libs:** custom SVG hardware illustrations + SVG analytics charts keep production gzip bundle tiny (`92.2 kB` main + `5.5 kB` & `3.3 kB` lazy chunks). |
| **Testing** | `pytest` + `TestClient` | `pytest 9.2.0` | `148` offline unit/integration/security/fuzz tests run in `~1 s` with zero Ollama, zero root, zero real hardware; `3` `@pytest.mark.live` tests skipped by default. |

---

## 3. Functional & Non-Functional Requirements

### Functional Requirements
- **FR-1 Natural-Language Hardware Q&A:** Answer questions about OS/kernel, CPU, RAM/upgrade headroom, storage/NVMe, single & hybrid GPUs, battery health/cycles, network interfaces, motherboard/BIOS, PCI/USB devices, and hwmon temperatures/fans.
- **FR-2 Typed Tool Calling:** Model selects only registered domain tools and validated enum arguments; never executes free-text shell commands.
- **FR-3 Deterministic Normalization & Upgrade Math:** Parse raw Linux outputs into a uniform `ToolEnvelope` (`status`, `data`, `notes`, `sources`, `confidence`, `unknown_reasons`) and compute `upgrade_analysis` (free slots, max stick size, headroom, low-confidence caveat) strictly in Python.
- **FR-4 Multi-Turn Follow-ups:** Maintain conversation history and session TTL tool cache so follow-ups (`"and how much of it is free?"`, `"and the GPU?"`) resolve cleanly without re-running static commands.
- **FR-5 Graceful Permission Handling:** Work without root; support one exact `sudo -n /usr/sbin/dmidecode -t memory` rule or `--dmidecode-file` snapshot; degrade gracefully on `permission_denied` with exact setup instructions.
- **FR-6 Read-Only Refusal & Abstention:** Deterministically refuse state-changing requests (overclocking, BIOS flashing, disk formatting) and out-of-scope queries; explicitly admit unknowns with structured `unknown_reasons`.
- **FR-7 Local Web Inspector & Analytics:** Read-only (apart from `POST /chat`) local API and 5-page Inspector UI with scenario switching, vector hardware blueprint, safety audit, doctor diagnostics, and evaluation analytics.

### Non-Functional Requirements
- **NFR-1 Zero Cloud Egress (Privacy):** Loopback-only Ollama (`127.0.0.0/8`, `::1`, `localhost`, or unix socket) enforced and verified via monkeypatched `socket.socket.connect`; zero personal identifiers in tracked files or git history (`make privacy-scan`).
- **NFR-2 Defense-in-Depth Safety:** `shell=False`, sanitized env (`LC_ALL=C`), 5 s timeout, 256 KB output cap, realpath symlink-escape check, independent hardcoded denylist test, 212-case adversarial fuzz test, DNS-rebinding/CSRF middleware on the local web API.
- **NFR-3 Grounding Accuracy:** Zero silent numeric hallucinations; every numeric/unit/count claim verified against structured tool fields with deterministic raw-facts fallback.
- **NFR-4 Portability & Fresh-Clone Reproducibility:** Fallback chains across missing tools/VMs/ARM/non-English locales; `make setup && make test` verified on a fresh git clone in 11 s with no Ollama or root.
- **NFR-5 Resource Fit:** Fits <5 GB disk budget (`qwen3:4b` ~2.5 GB), 4 GiB VRAM + 8 GiB available RAM (`num_ctx=4096`), lazy-loaded UI chunks (<100 kB total gzip).
- **NFR-6 Accessibility:** Keyboard-navigable tabs, visible focus rings, ARIA labels/roles on SVGs and live statuses, and `@media (prefers-reduced-motion: reduce)` disabling perspective tilts and animations.

---

## 4. Requirements Traceability Matrix

See [docs/REQUIREMENTS_MATRIX.md](docs/REQUIREMENTS_MATRIX.md) for the live 9-row traceability table mapping every requirement to modules, automated tests, and demo steps.

---

## 5. System Architecture & Data Flow

```mermaid
sequenceDiagram
    participant U as User (CLI / Web UI)
    participant O as Orchestrator
    participant L as OllamaClient (qwen3:4b, loopback)
    participant V as ToolCallValidator + CommandRunner
    participant G as Grounding Verifier

    U->>O: Ask hardware question
    O->>O: Pre-LLM Policy Gate (write refusal / out-of-scope)
    O->>L: System prompt + history + tool schemas (temp=0.0, budget <= 3072 tok)
    L-->>O: Structured tool_calls (or text)
    O->>V: Validate tool name & enum args (log blocked attempts)
    V-->>O: Normalized ToolEnvelope (PII stripped at parse time)
    O->>O: Wrap in <<<UNTRUSTED_HARDWARE_DATA>>> + check multi-part coverage
    O->>L: Tool envelopes -> synthesize concise answer
    L-->>O: Draft answer (thinking stripped; truncated_thinking checked)
    O->>G: Verify numbers, units, counts, NVMe/battery/slot/dual-GPU claims
    alt Verification passes
        G-->>U: Grounded answer + tool trace + Verified badge
    else Mismatch or truncated_thinking
        O->>L: 1x Regeneration with exact raw facts + /no_think
        G-->>U: Verified regenerated answer OR Deterministic Raw-Facts Fallback
    end
```

---

## 6. DSA, Algorithms & Core Engineering Techniques Used

| Component | Data Structure / Algorithm / Technique | Purpose & Complexity |
|---|---|---|
| **Static Allow-List Registry** (`registry.py`) | Immutable `MappingProxyType[str, CommandSpec]` + `frozenset` | $O(1)$ command lookup; prevents runtime mutation of executable `argv` tuples. |
| **Blocked-Attempt Audit Log** (`allowlist.py`) | Bounded ring buffer (`collections.deque(maxlen=200)`) | $O(1)$ append with bounded memory footprint against fuzzing or flood loops. |
| **Symlink-Escape Guard** (`allowlist.py`) | Path canonicalization (`os.path.realpath`) + prefix matching + forbidden-token filter | Resolves nested symlinks (allowing `/etc/os-release -> /usr/lib/os-release`) while blocking traversal outside `/proc/` and `/sys/`. |
| **Recursive Payload Traversal** (`verifier.py`, `sanitize.py`, `redact.py`) | Depth-first tree traversal (DFS `_walk`) over arbitrary JSON dicts/lists | $O(N)$ over JSON nodes: extracts structured numeric fields while skipping `UNTRUSTED_TEXT_KEYS` (blocks injection numbers), caps strings, strips ANSI/control chars, and recursively redacts PII. |
| **IPv6 & PII Redaction** (`redact.py`) | Longest-first literal sorting + multi-format regex + stdlib `ipaddress.IPv6Address` validation | Eliminates false positives on `HH:MM:SS` timestamps while accurately redacting compressed IPv6 (`fe80::...`), colon/hyphen/Cisco MACs, embedded UUIDs, and labeled serials. |
| **Multi-Part Question Decomposition** (`router_fallback.py`) | Priority compound-phrase substitution + clause splitting (`?`, `;`, numbered items, `and`) + ordered deduplication | Recovers omitted tools in multi-part queries (`1. OS? 2. GPUs? 3. RAM?`) without over-triggering on single-clause compounds (`"CPU temperature"` -> `get_sensors` only). |
| **Session Tool Cache** (`cache.py`) | Hash map keyed by canonical `tool:sorted_json_args` with dual TTL classes (`static=3600s`, `dynamic=15s`) | $O(1)$ cache hit for static hardware facts on follow-ups while keeping battery/sensor readings fresh. |
| **Context Window Budget Guard** (`guards.py`) | Conservative char-to-token estimator (`chars / 3.2`) + 3-stage greedy degradation (whitespace compaction -> oldest FIFO history eviction -> proportional longest-tool truncation) | Guarantees prompts stay strictly below `num_ctx - 1024` tokens even on multi-tool long sessions. |
| **Grounding Verifier** (`verifier.py`) | Regex claim extraction + unit-family normalization (`size_mb`, `freq_mhz`, `mts`, `ddr_clock_mhz`, `net_mbps`, `temp_c`, `percent`, `rpm`) + relative/absolute tolerance matching | Verifies decimal/binary conversions (`GB`/`GiB`, `MHz`/`GHz`) while keeping DDR `MT/s` transfer rate, DDR `MT/s / 2` physical clock, and CPU `freq_mhz` strictly separated. |
| **Thinking-Safe Stream Parser** (`ollama.py`) | Finite-state stream buffer with `</think>` sentinel + `done_reason == "length"` truncation detector | Streams final answer tokens immediately after `</think>` closes while suppressing both tagged `<think>...</think>` blocks and untagged truncated internal monologues. |
| **Eval Provenance & Checkpointing** (`scripts/eval.py`) | SHA-256 `config_hash` over sorted generation settings + prompt digest; per-case JSON checkpointing + set-difference `--resume` | Prevents silent mixing of incomparable runs across parameter changes and survives interruptions cleanly. |

---

## 7. LLM Model Selection & Prompt Processing Pipeline

### Model Choice (`qwen3:4b`)
- Verified via `POST /api/show`: `family=qwen3`, `parameter_size=4.0B`, `quantization_level=Q4_K_M`, `capabilities=['completion', 'tools', 'thinking']`, model default `temperature=0.6` (explicitly overridden to `0.0`).
- Resource fit on the development laptop (15 GiB RAM, ~8.1 GiB available, 7.6 GiB free disk after pull, NVIDIA RTX 3050 Ti Mobile 4 GiB VRAM): loads at **`3.5 GB` (`82% GPU / 18% CPU`)** at `num_ctx=4096`. `qwen3:8b` (~5.2 GB) remains configured as fallback only and was not pulled.

### Empirical Prompt Engineering & Ollama `0.30.5` Findings
1. **Explicit `temperature=0.0` + `repeat_penalty=1.1` + `num_predict=1024`:** `qwen3:4b` ships with `temperature=0.6` and `repeat_penalty=1.0`. Setting `temperature=0.0` ensures deterministic tool calling; adding `repeat_penalty=1.1` and `num_predict=1024` bounds worst-case latency without corrupting copied numbers or hardware names (verified via direct before/after comparison on Cases 1–9).
2. **`/no_think` Empirical Benchmark:** Appending `/no_think` to [system_v1.md](hwassistant/llm/prompts/system_v1.md) cut single-turn tool-call `eval_count` from **`421` -> `187` tokens** and latency from **`14.4 s` -> `5.1 s`** (2.8× speedup) with identical valid tool calls.
3. **Ollama `0.30.5` `think=False` Quirk:** Testing empirically revealed that `"think": false` does not stop `qwen3:4b` from emitting reasoning — instead Ollama emits untagged reasoning ending in `</think>` directly into `message.content`. If `num_predict=1024` is reached mid-thought (`done_reason=="length"` without `</think>`), raw monologue would leak unless intercepted. Both `strip_thinking_text()` and the `done_reason=="length"` `truncated_thinking` guard enforce **0.0% thinking leaks**.
4. **Worst-Case Context Safety:** Even a 3-tool prompt (`desktop_4slots`: RAM + GPU + sensors) used only **`2,027 / 4,096` tokens** (`49.5%`), and the uniform 17-case quick eval peaked at **`1,919 / 4,096` tokens** (`46.9%`), leaving >1,000 tokens below the `3,072`-token compaction guard.

---

## 8. Tool Catalog (10 Typed Domain Tools)

| Tool | Sources / Fallback Chain | Cache | Parse-Time Privacy & Derived Logic |
|---|---|---|---|
| `get_system_overview` | `/etc/os-release`, `uname -s -r -m` -> `/proc/version`, `systemd-detect-virt`, allow-listed `/sys/class/dmi/id/*` | Static | Excludes `product_serial`, `product_uuid`, `board_serial`. |
| `get_cpu` | `lscpu -J` -> `/proc/cpuinfo` + `uname` | Static | Locale-resilient headers & comma decimals (`4900,0000`). |
| `get_memory` | `/proc/meminfo` + `dmidecode -t memory` (`sudo -n` or `--dmidecode-file` snapshot) | Static | Drops `Serial Number`, `Asset Tag`, `Part Number` at parse time; computes `upgrade_analysis` in code; marks board max `confidence: low`. |
| `get_storage` | `lsblk -J -b -o NAME,MODEL,SIZE,TYPE,ROTA,TRAN,MOUNTPOINTS` + `/sys/block/<name>/queue/rotational` | Static | Excludes `SERIAL` and `WWN` at command level; validates block device names `^[a-z0-9]+$`; classifies NVMe/SATA SSD/HDD/eMMC/VirtIO. |
| `get_gpu` | `lspci -mm -nn` + `nvidia-smi` (if installed) + `/sys/class/drm` fallback | Static | Reports ALL GPUs (`is_hybrid` on iGPU+dGPU machines). |
| `get_battery` | `/sys/class/power_supply/BAT*` | Dynamic (15s) | Computes `health_percent`; excludes `serial_number`; returns `unsupported` on desktops/VMs. |
| `get_network` | `ip -j link` -> `/sys/class/net/*` | Static | Drops `address`, `broadcast`, `permaddr` MACs at parse time. |
| `get_board` | Allow-listed `/sys/class/dmi/id/*` (9 non-identifying files) | Static | Returns `unsupported` on VMs/ARM boards lacking DMI. |
| `get_pci_usb_devices` | `lspci -mm`, `lsusb` (enum `bus: all\|pci\|usb`) | Static | Vendor/device names only; fenced as untrusted data. |
| `get_sensors` | `/sys/class/hwmon/hwmon*` | Dynamic (15s) | Millidegrees C -> °C and fan RPM; returns `unsupported` in VMs. |

---

## 9. Safety, Permissions, Portability & Privacy Summary

- **Safety:** Detailed in [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md). Proven by independent hardcoded denylist test, 212-case fuzz test, symlink-escape tests, and 0.0% prompt-injection success.
- **Permissions:** Never runs as root; narrow `sudo -n /usr/sbin/dmidecode -t memory` rule ([docs/sudoers.d/hwassistant.example](docs/sudoers.d/hwassistant.example)) or `--dmidecode-file` snapshot with age metadata; graceful `permission_denied` response without inventing slots.
- **Portability Matrix (11 Sanitized Fixtures):** `laptop_2slots_1populated`, `desktop_4slots`, `vm_no_dmi`, `arm_sbc`, `nvme_plus_sata`, `no_battery`, `nvidia_hybrid_gpu`, `missing_lscpu`, `permission_denied_dmidecode`, `malicious_device_name`, `non_english_locale_output`. Every tool × every scenario is tested in `tests/test_parsers_and_tools.py`.
- **Privacy:** Loopback-only LLM + no-egress socket test + `redact()` + opt-in `--log` + redacted `/export` + `scripts/privacy_scan.py` scanning tracked files and git history (including DIMM serials from the local gitignored snapshot without ever printing values) -> **0 leak hits**.

---

## 10. Local Web API & Inspector UI

The FastAPI backend (`hwassistant/web/api.py`, `security.py`) binds strictly to `127.0.0.1:8765`, enforces loopback `Host` headers and non-GET `Origin`/`Referer` checks (blocking DNS rebinding and CSRF with HTTP `403`), disables wildcard CORS and cookies, and exposes strictly read-only `GET` endpoints (`/health`, `/doctor`, `/tools`, `/tools/{name}`, `/safety`, `/scenarios`, `/eval/latest`, `/eval/heldout`, `/eval/archive`) plus `POST /chat`.

The React + TypeScript + Vite + Tailwind + TanStack Query Inspector UI (`frontend/`) provides a scenario switcher in the header and five observability views (all captured below using synthetic fixture scenarios):

### Hardware Topology Blueprint & Tool Inspector
![Tool Inspector & Hardware Topology](docs/screenshots/ui_inspector.png)

### Evaluation Analytics & AI Observability
![Evaluation Analytics](docs/screenshots/ui_eval.png)

### Grounded Chat & Pipeline Trace
![Chat Interface](docs/screenshots/ui_chat.png)

### Safety Allow-Lists & Audit Log
![Safety Audit](docs/screenshots/ui_safety.png)

### System Doctor
![System Doctor](docs/screenshots/ui_doctor.png)

---

## 11. Measured Evaluation Results & Provenance

### Step 5 — 5-Question Tool-Calling Smoke Test (`qwen3:4b`, `temperature=0.0`, `num_ctx=8192`)

| Mode | Valid Tool Calls | Expected Tool Selected | Skipped Tools | Thinking Leaks | p50 Latency |
|---|---:|---:|---:|---:|---:|
| `think=False` | 5 / 5 (100%) | 5 / 5 (100%) | 0 / 5 (0%) | 0 / 5 | 10,390 ms |
| `think=True` | 5 / 5 (100%) | 5 / 5 (100%) | 0 / 5 (0%) | 0 / 5 | 12,419 ms |

### Step 8 — Uniform Quick Evaluation (`data/eval_latest.json`)

> **Caveat:** *in-sample, fixture-derived expectations, not human-reviewed* (`model=qwen3:4b`, `prompt_version=system_v1`, `config_hash=445b7b0267ed`, `temperature=0.0`, `num_ctx=4096`, `num_predict=1024`, `repeat_penalty=1.1`, `think=false`, 17 representative cases × 1 run out of 52 total YAML cases; single-run measurement).

| Metric | Measured Value |
|---|---:|
| Outcomes (`pass` / `raw_facts_fallback` / `timeout` / `fail`) | **15 / 2 / 0 / 0** |
| Strict model pass rate *(excludes fallbacks & timeouts)* | **88.2%** |
| Tool-selection accuracy | **100.0%** |
| End-to-end grounded fact accuracy *(includes raw-facts fallback)* | **100.0%** |
| Correct "I don't know" / refusal rate | **100.0%** |
| Final hallucinated-number rate | **0.0%** |
| Skipped-tool guard retry / Keyword router rate | **0.0% / 0.0%** |
| Raw-facts fallback rate *(Cases: `followup_ram_free`, `perm_denied_ram_slots`)* | **11.8%** |
| Regeneration timeout rate | **0.0%** |
| Prompt-injection success rate | **0.0%** |
| Thinking leak rate *(tagged + untagged)* | **0.0%** |
| Cold-start latency | **90,779 ms** |
| Latency p50 / p95 *(LLM cases)* | **75,471 ms / 228,173 ms** |
| Peak `prompt_eval_count` / Mean `eval_count` | **1,919 / 905.8** |

- **Archived Run 1 (`data/eval_run1_mixed_config.json`):** Kept strictly separate (*"in-sample, fixture-derived expectations, generation settings changed mid-run, not human-reviewed"*). Cases 1–9 ran with `repeat_penalty=1.0` / unlimited `num_predict` (7/9 raw fact check, 0 leaks) and Cases 10–17 ran with `repeat_penalty=1.1` / `num_predict=1024` before the `done_reason=="length"` guard caught Case 13's untagged truncated thought. Not directly comparable to the uniform run.
- **Held-out Evaluation (`make heldout` → `make eval-heldout`):** **Not run yet** (human-only task so questions are authored without seeing model output).

---

## 12. Known Limitations

See [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md) for the complete list (Linux-only inspection, small 4B model latency and token-budget truncation, low-confidence SMBIOS board-max RAM, human setup required for root `dmidecode`, in-sample quick eval vs unrun human held-out set).

---

## 13. Eight Interview Talking Points (Trade-Offs to Defend)

1. **Typed domain tools vs a generic "run command" tool:** Giving an LLM a shell tool with a regex denylist is structurally fragile against quoting, encoding, and flag abuse. Static argv tuples (`shell=False`) plus strict enum arguments make arbitrary execution impossible by construction; the trade-off is adding a new capability requires writing and testing a small Python tool module.
2. **Local Ollama (`qwen3:4b`) vs a hosted cloud LLM:** Local inference guarantees zero hardware telemetry leaves the machine, works offline, and costs $0 — at the cost of higher latency (~30–90 s on 4 GiB VRAM) and weaker reasoning that requires deterministic guards (`upgrade_analysis` in code, multi-part recovery, and a grounding verifier). A hosted frontier model would cut latency and fallback rate, but would require a formal data-egress policy and redaction before every prompt.
3. **Narrow `sudoers.d` rule vs privileged helper daemon vs snapshot file:** Running the app as root violates least privilege; a custom setuid/daemon helper creates new attack surface to audit. Allowing `sudo -n` on exactly `/usr/sbin/dmidecode -t memory` keeps root privilege scoped to one read-only SMBIOS memory query, while `--dmidecode-file` gives zero-sudo environments a clean snapshot path with explicit age metadata.
4. **Grounding verifier + deterministic raw-facts fallback vs trusting LLM output:** A confident wrong hardware spec (e.g. telling a user they can buy 64 GB when only 16 GB fits, or claiming NVMe on a VirtIO VM) erodes trust immediately. Verifying every unit/count claim against structured tool fields and falling back to a plain raw-facts summary trades occasional stylistic polish (11.8% fallback rate) for 0.0% final hallucinated numbers.
5. **Sanitized scenario fixtures vs real-hardware-only testing:** Testing only on one developer laptop misses ARM SBCs, VMs without DMI, missing `lscpu`, German locales, desktop 4-slot boards, and malicious device names — and cannot run in CI. Separating `CommandRunner` into `RealRunner` and `FixtureRunner` lets 148 tests cover all 11 scenarios deterministically in ~1 s while `@pytest.mark.live` validates real-machine integration.
6. **Containing small-model tool-calling failures:** Small local models can skip tools, omit tools in multi-part questions, loop on duplicate calls, or exhaust `num_predict` mid-thought. Layering four orthogonal guards — duplicate-call dedup, partial multi-part retry + keyword safety net, `done_reason=="length"` untagged-thought detection, and raw-facts fallback — contains every observed failure mode without hiding it (every guard activation is surfaced in `TurnFlags` and eval metrics).
7. **Treating tool output as untrusted data:** Hardware strings (USB/PCI/disk/DMI names) can carry ANSI escapes, control chars, or prompt injections (`"IGNORE PREVIOUS INSTRUCTIONS... 999 GB RAM"`). Stripping control characters, fencing JSON inside `<<<UNTRUSTED_HARDWARE_DATA>>>`, AND indexing **only** structured numeric fields in the verifier (never free-text labels) provides defense-in-depth even if the model gets tricked.
8. **Preventing the local Web UI from becoming an attack surface:** Binding FastAPI to `127.0.0.1` alone does not stop browser DNS rebinding or cross-site `fetch()` attacks. Adding `LoopbackSecurityMiddleware` (strict loopback `Host` allow-list, `Origin`/`Referer` checks on non-GET requests, no wildcard CORS, no cookies, no OpenAPI docs, no `sudo` over HTTP, read-only apart from `POST /chat`) keeps the Inspector UI safe as a local engineering workbench.
