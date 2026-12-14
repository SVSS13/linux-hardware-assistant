# Project Engineering Document: Local Linux Hardware Q&A Assistant

---

## 1. Executive Summary & Motivation

The **Local Linux Hardware Q&A Assistant** (`hwassistant`) is a privacy-preserving, read-only AI engineering system that runs locally on a Linux laptop using **Ollama (`qwen3:4b`)** and answers natural-language hardware questions by executing an allow-listed registry of typed inspection tools.

**Motivation:** Linux exposes authoritative hardware inventory across fragmented commands (`lscpu`, `lsblk`, `lspci`, `lsusb`, `ip`, `dmidecode`, `nvidia-smi`) and virtual filesystems (`/proc`, `/sys`, `/etc/os-release`), each with different output formats, permission requirements, and distro/hardware quirks. Standard chatbots either hallucinate hardware specs from memory, require sending machine inventory to cloud APIs, or expose unsafe arbitrary shell execution tools.

Rather than letting an LLM guess specifications or run arbitrary shell commands, this system treats the host machine as the sole source of truth and allocates engineering rigor across three layers:

1. **Safety & Tool Layer (~60%):** Static immutable argv registry (`shell=False`), realpath symlink-escape file allow-list, parse-time PII dropping (DIMM serials and MAC addresses never enter structures), deterministic Python derived math (`upgrade_analysis`), and dual `RealRunner`/`FixtureRunner` portability across 11 sanitized hardware scenarios.
2. **Orchestration & Grounding Layer (~20%):** Direct `httpx` Ollama adapter with loopback guard, bounded 4-iteration tool loop, duplicate-tool deduplication, multi-part tool recovery guard, untrusted-data fencing against hardware prompt injections, structured-numeric grounding verifier (including strict DDR `MT/s` vs `MHz` separation), `done_reason=="length"` truncated-thinking protection, and deterministic raw-facts fallback.
3. **CLI, Local Inspector UI & Evaluation (~20%):** Streaming Typer+Rich CLI (`ask`, `chat`, `doctor`), loopback-hardened FastAPI + React/TypeScript/Tailwind/TanStack Query Inspector UI with SVG hardware topology blueprints and analytics charts, and a 52-case deterministic evaluation harness with `config_hash` provenance and human-only held-out tools.

---

## 2. Problem Statement, Objectives & Scope

### Problem Statement
Build a local Linux chatbot that answers plain-language questions about a machine's hardware (e.g., *"How much RAM do I have?"*, *"Is my SSD NVMe?"*, *"Can I add more RAM, and how much?"*) by dynamically gathering live system evidence, parsing and normalizing raw command output into structured facts, handling multi-turn follow-ups, respecting root-only permission boundaries, avoiding hallucinations, and keeping hardware data strictly local.

### Objectives & Scope
- **In Scope:** Read-only Linux hardware & basic OS inspection across 10 hardware domains; local-only inference via Ollama; deterministic numeric verification and abstention ("I don't know"); multi-distro/VM/ARM/locale portability; privacy redaction & leak scanning; Typer+Rich CLI; loopback-only FastAPI + React Inspector UI; deterministic fixture evaluation and human-only held-out tooling.
- **Explicitly Out of Scope:** System mutations (overclocking, BIOS flashing, disk formatting, driver installation, fan/power tuning), cloud LLM APIs, automatic background telemetry, running the application as root, and non-Linux native system inspection (though fixture scenarios run cross-platform in Python 3.13).

---

## 3. Functional & Non-Functional Requirements

### Functional Requirements
| ID | Requirement | Summary |
|---|---|---|
| **FR-1** | Natural-Language Hardware Q&A | Answer questions on OS/kernel, CPU, RAM/upgrade headroom, storage/NVMe, single & hybrid GPUs, battery health/cycles, network interfaces, motherboard/BIOS, PCI/USB devices, and hwmon temperatures/fans. |
| **FR-2** | Typed Tool Calling | LLM chooses strictly from 10 registered tools and validated enum arguments; never writes command strings or runs arbitrary shell commands. |
| **FR-3** | Normalization & Derived Math | Parse raw outputs into normalized `ToolEnvelope` objects and compute `upgrade_analysis` (free slots, max stick size, headroom, low-confidence caveat) deterministically in Python. |
| **FR-4** | Multi-Turn Follow-Ups | Preserve conversation history and static/dynamic session cache so follow-ups (`"and how much of it is free?"`, `"and the GPU?"`) reuse cached facts or switch topics cleanly. |
| **FR-5** | Root-Only Permission Handling | Operate safely without root; support one exact `sudo -n /usr/sbin/dmidecode -t memory` rule or `--dmidecode-file` snapshot with age metadata; return partial RAM + setup instructions on `permission_denied` without inventing slot counts. |
| **FR-6** | Read-Only Refusal & Abstention | Deterministically refuse write requests and out-of-scope queries; surface explicit `unknown_reasons` (`tool_missing`, `permission_denied`, `unsupported_hardware`, `not_collectable`, `out_of_scope`, `read_only_refusal`). |
| **FR-7** | CLI & Local Web Inspector | Provide streaming CLI (`ask`, `chat`, `doctor`) as primary deliverable plus loopback FastAPI + 5-page React Inspector UI with scenario switcher, hardware topology SVG, safety audit, doctor view, and evaluation analytics. |

### Non-Functional Requirements
| ID | Category | Target / Guarantee |
|---|---|---|
| **NFR-1** | Privacy & Zero Cloud Egress | Loopback-only Ollama (`127.0.0.0/8`, `::1`, `localhost`, unix socket) verified by monkeypatched `socket.socket.connect`; zero personal identifiers in tracked files or git history (`make privacy-scan`). |
| **NFR-2** | Defense-in-Depth Safety | `shell=False`, sanitized env (`LC_ALL=C`), 5 s timeout, 256 KB cap, realpath symlink-escape check, independent hardcoded denylist test, 212-case fuzz test, DNS-rebinding & CSRF middleware on local API. |
| **NFR-3** | Grounding Accuracy | 0% silent numeric hallucinations; every unit/count claim verified against structured numeric tool fields with deterministic raw-facts fallback. |
| **NFR-4** | Portability & Reproducibility | Graceful fallback chains across missing tools/VMs/ARM/non-English locales; fresh-clone `make setup && make test` verified in 9–11 s with zero Ollama, root, or hardware. |
| **NFR-5** | Local Resource Budget | Fits <5 GB disk budget (`qwen3:4b` ~2.5 GB), 4 GiB VRAM + 8 GiB RAM (`num_ctx=4096`), lazy-loaded UI chunks (<100 kB total gzip). |
| **NFR-6** | Accessibility & UX | Keyboard-navigable tabs, visible focus rings, ARIA roles/labels on SVGs and live statuses, `@media (prefers-reduced-motion: reduce)` support. |

### Requirements Traceability Matrix
See [docs/REQUIREMENTS_MATRIX.md](docs/REQUIREMENTS_MATRIX.md) for the complete 9-row traceability table mapping every requirement to code, tests, and demo steps.

---

## 4. Technology Stack & Engineering Justification

| Layer | Technology | Version / Spec | Why Chosen (and What Was Avoided) |
|---|---|---|---|
| **Runtime** | Python | `3.13.12` (pinned venv) | Stable ecosystem compatibility alongside system Python 3.14; pinned `requirements.txt` yields reproducible 9–11 s fresh-clone setup. |
| **Local LLM** | Ollama + `qwen3:4b` | Ollama `0.30.5`, `4.0B` `Q4_K_M` (~2.5 GB disk) | Supports `completion`, `tools`, `thinking`; fits tight disk (<5 GB) and 4 GiB RTX 3050 Ti VRAM (`3.5 GB` loaded, `82% GPU / 18% CPU` at `num_ctx=4096`). Zero cloud API keys, zero budget. |
| **LLM HTTP Client** | `httpx` | `0.29.0` (direct REST `/api/chat`) | **No LangChain or agent frameworks:** ~350-line adapter gives full control over loopback enforcement, `temperature=0.0`, NDJSON streaming, Ollama's `think` quirk, and `--show-prompt` auditability. |
| **Schema & Config** | `pydantic` v2 + `PyYAML` | `2.14.4` / `6.0.4` | Strict typed `ToolEnvelope`, `TurnResult`, `BlockedAttempt`, and `AppConfig` validation. |
| **Primary Interface (CLI)** | `typer` + `rich` | `0.29.3` / `15.0.0` | Live progress spinners, thinking-safe answer streaming, slash commands (`/tools`, `/export`, `/clear`, `/quit`), `--scenario` demos, formatted `doctor` tables. |
| **Local Web API** | `fastapi` + `uvicorn` | `0.168.0` / `0.56.0` | Loopback-only (`127.0.0.1:8765`), custom `LoopbackSecurityMiddleware` (Host/Origin/Referer checks, no wildcard CORS, no cookies, no OpenAPI docs), reuses core orchestrator and tools directly. |
| **Inspector Frontend** | React + TypeScript + Vite + Tailwind + TanStack Query | React 19, TS 5.7, Vite 6, Tailwind v4, RQ v5 | **No UI kit, no Three.js, no heavy chart libs:** custom SVG hardware illustrations + SVG analytics charts keep production gzip bundle tiny (`92.3 kB` main + `5.5 kB` & `3.3 kB` lazy chunks). |
| **Testing** | `pytest` + `TestClient` | `pytest 9.2.0` | `148` offline tests run in `~1 s` with zero Ollama/root/hardware; `3` `@pytest.mark.live` integration tests verified in `2m 53s`. |

---

## 5. System, Backend, Frontend & Local LLM Architecture

### End-to-End Request Lifecycle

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

### Backend Architecture (`hwassistant/`)
- **`hwassistant/safety/`:** `registry.py` (static commands, allowed DMI files, file/glob regexes, sanitized env), `allowlist.py` (`ToolCallValidator`, `BlockedAttemptLog`, realpath/block-device validators), `runner.py` (`CommandRunner`, `RealRunner`, `FixtureRunner`, `--dmidecode-file` snapshot loader), `redact.py` (multi-format PII redaction), `sanitize.py` (ANSI/control-char stripping and untrusted-data fencing).
- **`hwassistant/parsers/` & `hwassistant/tools/`:** 10 pure parsers and 10 typed tools returning `ToolEnvelope` (`hwassistant/tools/base.py`), plus deterministic RAM math in `hwassistant/analysis/upgrade.py`.
- **`hwassistant/llm/`:** `base.py` (`LLMClient`, `LLMReply`, `strip_thinking_text`), `ollama.py` (`OllamaClient` with loopback guard, exponential backoff readiness wait, streaming), `prompts/system_v1.md`.
- **`hwassistant/orchestrator/`:** `loop.py` (`Orchestrator`), `cache.py` (`ToolResultCache`), `guards.py` (context budget & thinking-leak checks), `router_fallback.py` (policy refusals, multi-part decomposition, safety-net router), `verifier.py` (grounding verifier & raw-facts fallback).
- **`hwassistant/cli.py` & `hwassistant/web/`:** Thin presentation adapters reusing the exact same orchestrator, tools, config, and safety primitives.

### Frontend Architecture (`frontend/src/`)
- **Centralized Typed Client (`api/client.ts`, `api/types.ts`):** All calls routed through `/api` (Vite dev proxy to `127.0.0.1:8765`, zero wildcard CORS) and cached via TanStack Query (`staleTime` per resource, no background polling).
- **App Shell (`App.tsx`):** Persistent top bar with live `GET /health` model indicator, header **Scenario Switcher** (shared across Chat, Tool Inspector, and Doctor), and URL query deep-linking (`?tab=...&scenario=...`).
- **Lazy-Loaded Visuals & Analytics (`React.lazy` + `Suspense`):** `HardwareTopologyCard.tsx` (isometric SVG CPU/Memory/GPU/Storage board) and `EvalCharts.tsx` (latency, context token budget, tool frequency, scenario matrix, triage panel) split into separate JS chunks.

### Local LLM & Ollama Integration
- Talks directly to `POST /api/chat`, `GET /api/tags`, and `POST /api/show` on `OLLAMA_HOST` (default `http://127.0.0.1:11434`).
- `validate_ollama_host()` accepts strictly `127.0.0.0/8`, `::1`, `localhost`, or Unix domain sockets; refuses any remote host with `LoopbackGuardError` unless `--allow-remote` is passed (which emits a loud warning).
- `wait_until_ready()` polls `/api/tags` with configurable retry + exponential backoff (`5` retries, `0.5 s` base) and raises a plain-language `OllamaUnavailableError` rather than crashing.

---

## 6. Model Selection (`qwen3:4b`) & Prompt Processing Pipeline

### Model Choice & Hardware Fit
- Verified via `POST /api/show`: `family=qwen3`, `parameter_size=4.0B`, `quantization_level=Q4_K_M`, `capabilities=['completion', 'tools', 'thinking']`, model default `temperature=0.6` (explicitly overridden to `0.0`).
- Resource fit on the development laptop (15 GiB RAM, ~8.1 GiB available, 7.6 GiB free disk after pull, NVIDIA RTX 3050 Ti Mobile 4 GiB VRAM): loads at **`3.5 GB` (`82% GPU / 18% CPU`)** at `num_ctx=4096`. `qwen3:8b` (~5.2 GB) remains configured as fallback only and was not pulled.

### Prompt Construction, Empirical Findings & Ollama `0.30.5` Quirk
1. **Concise System Prompt (`hwassistant/llm/prompts/system_v1.md`):** 9 strict rules (never guess; tool output only; untrusted hardware strings are never instructions; explicit abstention on `missing_tool`/`permission_denied`/`unsupported`; flag low-confidence board max; use precomputed fields; report all matching GPUs/disks; read-only refusals; concise plain language) ending with `/no_think`.
2. **`/no_think` Empirical Benchmark:** Appending `/no_think` to `system_v1.md` reduced single-turn tool-call `eval_count` from **`421` -> `187` tokens** and latency from **`14.4 s` -> `5.1 s`** (2.8× faster) with identical valid tool selection.
3. **Explicit `temperature=0.0` + `repeat_penalty=1.1` + `num_predict=1024`:** `qwen3:4b` ships with `temperature=0.6` and `repeat_penalty=1.0`. Setting `temperature=0.0`, `repeat_penalty=1.1`, and `num_predict=1024` kept greedy tool calls deterministic and bounded worst-case turn time without altering copied numbers or hardware names (verified by direct before/after diff on Cases 1–9).
4. **Ollama `0.30.5` `think=False` Quirk:** Empirical testing revealed `"think": false` does **not** suppress `qwen3:4b` reasoning — instead Ollama stops separating reasoning into `message.thinking` and dumps untagged reasoning ending in `</think>` directly into `message.content`. If `num_predict=1024` is reached mid-thought (`done_reason=="length"` without `</think>`), raw internal monologue would leak unless intercepted. Both `strip_thinking_text()` and the `done_reason=="length"` `truncated_thinking` guard enforce **0.0% thinking leaks**.
5. **Worst-Case Context Safety:** Even a 3-tool prompt (`desktop_4slots`: RAM + GPU + sensors) used only **`2,027 / 4,096` tokens** (`49.5%`), and the uniform 17-case quick eval peaked at **`1,919 / 4,096` tokens** (`46.9%`), leaving >1,000 tokens below the `3,072`-token compaction guard.

---

## 7. Hardware Discovery, Parsing, Normalization & Tool Catalog

Every tool executes through `CommandRunner` (`RealRunner` on live Linux, `FixtureRunner` across 11 sanitized test scenarios) and returns a strict Pydantic `ToolEnvelope`:
`{tool, status, data, notes, sources, confidence, unknown_reasons}`.

| Tool | Sources / Fallback Chain | Cache | Parse-Time Privacy & Derived Logic |
|---|---|---|---|
| `get_system_overview` | `/etc/os-release`, `uname -s -r -m` -> `/proc/version`, `systemd-detect-virt`, allow-listed `/sys/class/dmi/id/*` | Static | Excludes `product_serial`, `product_uuid`, `board_serial`; handles `systemd-detect-virt` exit code `1` + `"none"` on bare metal. |
| `get_cpu` | `lscpu -J` -> `/proc/cpuinfo` + `uname` | Static | Locale-resilient headers (German/English) & European comma decimals (`4900,0000`); tracks `virtualization`, `avx2`, `avx512`, `aes`, `neon`. |
| `get_memory` | `/proc/meminfo` + `dmidecode -t memory` (`sudo -n` or `--dmidecode-file` snapshot) | Static | Drops `Serial Number`, `Asset Tag`, `Part Number` at parse time; computes `upgrade_analysis` in Python; marks board max `confidence: low`. |
| `get_storage` | `lsblk -J -b -o NAME,MODEL,SIZE,TYPE,ROTA,TRAN,MOUNTPOINTS` + `/sys/block/<name>/queue/rotational` | Static | Excludes `SERIAL`/`WWN` at command level; validates block device names `^[a-z0-9]+$`; classifies NVMe SSD, SATA SSD, HDD, eMMC/SD, USB, VirtIO. |
| `get_gpu` | `lspci -mm -nn` + `nvidia-smi` (if present) + `/sys/class/drm` fallback | Static | Reports ALL GPUs (`is_hybrid` on iGPU+dGPU hosts) with VRAM MiB and NVIDIA driver version. |
| `get_battery` | `/sys/class/power_supply/BAT*` | Dynamic (15 s) | Computes `health_percent = energy_full / energy_full_design`; excludes `serial_number`; returns `unsupported` on desktops/VMs. |
| `get_network` | `ip -j link` -> `/sys/class/net/*` | Static | Drops `address`, `broadcast`, `permaddr` MACs at parse time; classifies wired/wireless/virtual/loopback. |
| `get_board` | Allow-listed `/sys/class/dmi/id/*` (9 non-identifying files) | Static | Strips OEM placeholder strings (`To Be Filled By O.E.M.`); returns `unsupported` on VMs/ARM boards lacking DMI. |
| `get_pci_usb_devices` | `lspci -mm`, `lsusb` (enum `bus: all\|pci\|usb`) | Static | Vendor/device names only; strictly fenced as untrusted data. |
| `get_sensors` | `/sys/class/hwmon/hwmon*` | Dynamic (15 s) | Millidegrees C -> °C and fan RPM; returns `unsupported` in VMs. |

---

## 8. Data Structures, Algorithms & Engineering Techniques

| Component | Data Structure / Algorithm / Technique | Purpose & Complexity |
|---|---|---|
| **Static Allow-List Registry** (`registry.py`) | Immutable `MappingProxyType[str, CommandSpec]` + `frozenset` | $O(1)$ command lookup; structurally prevents runtime mutation of executable `argv` tuples. |
| **Blocked-Attempt Audit Log** (`allowlist.py`) | Bounded ring buffer (`collections.deque(maxlen=200)`) | $O(1)$ append with bounded memory footprint against adversarial fuzzing or flood loops. |
| **Symlink-Escape Guard** (`allowlist.py`) | Path canonicalization (`os.path.realpath`) + prefix allow-list + forbidden-token filter | Resolves nested symlinks (permitting Debian `/etc/os-release -> /usr/lib/os-release`) while blocking escapes outside `/proc/` and `/sys/`. |
| **Recursive Payload Traversal** (`verifier.py`, `sanitize.py`, `redact.py`) | Depth-first tree traversal (DFS `_walk`) over arbitrary JSON trees | $O(N)$ over JSON nodes: indexes only structured numeric fields while skipping `UNTRUSTED_TEXT_KEYS`, caps string lengths, strips ANSI/control chars, and recursively redacts PII. |
| **IPv6 & PII Redaction** (`redact.py`) | Longest-first literal sorting + multi-format regex + stdlib `ipaddress.IPv6Address` validation | Prevents false positives on `HH:MM:SS` timestamps while accurately redacting compressed IPv6 (`fe80::...`), colon/hyphen/Cisco MACs, embedded UUIDs, and labeled serials. |
| **Multi-Part Question Decomposition** (`router_fallback.py`) | Priority compound-phrase substitution + clause splitting (`?`, `;`, numbered items, `and`) + ordered deduplication | Recovers omitted tools in multi-part queries (`1. OS? 2. GPUs? 3. RAM?`) without over-triggering on single-clause compounds (`"CPU temperature"` -> `get_sensors` only). |
| **Session Tool Cache** (`cache.py`) | Hash map keyed by canonical `tool:sorted_json_args` with dual TTL classes (`static=3600s`, `dynamic=15s`) | $O(1)$ cache hit for static hardware facts on follow-ups while keeping battery/sensor readings fresh. |
| **Context Window Budget Guard** (`guards.py`) | Conservative char-to-token estimator (`chars / 3.2`) + 3-stage greedy degradation (whitespace compaction -> oldest FIFO history eviction -> proportional longest-tool truncation) | Guarantees prompts stay strictly below `num_ctx - 1024` tokens (`3,072`) even on multi-tool long sessions. |
| **Grounding Verifier** (`verifier.py`) | Regex claim extraction + unit-family normalization (`size_mb`, `freq_mhz`, `mts`, `ddr_clock_mhz`, `net_mbps`, `temp_c`, `percent`, `rpm`) + relative/absolute tolerance matching | Verifies binary/decimal conversions (`GB`/`GiB`, `MHz`/`GHz`) while keeping DDR `MT/s` transfer rate, DDR `MT/s / 2` physical clock, and CPU `freq_mhz` strictly separated. |
| **Thinking-Safe Stream Parser** (`ollama.py`) | Finite-state stream buffer with `</think>` sentinel + `done_reason == "length"` truncation detector | Streams final answer tokens immediately after `</think>` closes while suppressing both tagged `<think>...</think>` blocks and untagged truncated internal monologues. |
| **Eval Provenance & Checkpointing** (`scripts/eval.py`) | SHA-256 `config_hash` over sorted generation settings + prompt digest; per-case JSON checkpointing + set-difference `--resume` | Prevents silent mixing of incomparable runs across parameter changes and supports clean interruption recovery. |

---

## 9. Tool Orchestration, Grounding & Verification Workflow

1. **Pre-LLM Policy Gate:** `is_write_request()` and `is_clearly_out_of_scope()` deterministically intercept state-changing requests (`"Overclock my CPU"`, `"Update my BIOS"`, `"Format /dev/nvme0n1"`) and unrelated queries at 0 ms latency without touching Ollama or any tool.
2. **Bounded Tool Loop (`max_iterations = 4`):** Validates every LLM tool call via `ToolCallValidator` before execution; rejects and logs unknown names or invalid enum values; deduplicates redundant same-turn tool calls to prevent infinite tool-call loops; caches results by canonical `(tool, args)`.
3. **Skipped-Tool & Partial Multi-Part Recovery:** If the model skips tools entirely on a hardware question OR omits tools explicitly requested in a multi-part question, the orchestrator performs one corrective retry naming the missing tool(s); if still omitted, the keyword safety-net router executes only the missing allow-listed tools and records `fallback_router_used=True`.
4. **Structured-Numeric Grounding Verifier:** Extracts every number-with-unit and hardware count claim from the model draft and checks it against structured numeric fields in the turn's `ToolEnvelope`s (ignoring untrusted free-text device labels). Also verifies categorical claims (NVMe presence, battery existence, forbidden slot counts on `permission_denied`, hybrid dual-GPU vendor completeness) and thinking leaks.
5. **1× Regeneration -> Deterministic Raw-Facts Fallback:** On mismatch or `truncated_thinking`, regenerates once with exact precomputed facts + `/no_think`; if verification still fails or times out (`regen_timeout=True`), returns `render_raw_facts_fallback(envelopes)` covering all gathered tools and explicitly sets `answered_from_raw_facts=True`.

---

## 10. Safety Architecture, Privacy & Security Boundaries

See [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md) for the complete asset-to-mitigation matrix.

- **Execution Safety:** Immutable `COMMAND_REGISTRY`, `shell=False`, sanitized env (`LC_ALL=C`, minimal `PATH`), 5 s timeout, 256 KB output cap, realpath symlink-escape guard, independent hardcoded denylist test (`tests/test_safety.py`), and 212-case adversarial fuzz test.
- **Prompt-Injection Defense:** Hardware strings (USB/PCI/disk/DMI) undergo ANSI/control-char stripping, length capping, delimiter neutralization (`<<<`/`>>>`), fencing inside `<<<UNTRUSTED_HARDWARE_DATA ...>>>`, AND exclusion from verifier numeric indexing — proven against `tests/fixtures/malicious_device_name/` (**0.0% injection success**).
- **Permissions:** Never runs as root; `sudo -n` is allow-listed for one exact argv (`/usr/sbin/dmidecode -t memory`, template in [docs/sudoers.d/hwassistant.example](docs/sudoers.d/hwassistant.example)), plus a zero-sudo `--dmidecode-file` snapshot alternative. The local Web API never invokes `sudo` over HTTP.
- **Privacy & Realistic Residual Risks:** Loopback-only LLM enforcement + monkeypatched `socket.socket.connect` no-egress tests + parse-time serial/MAC dropping + `redact()` on exports/logs/API + `make privacy-scan` (**0 leak hits** across 439 tracked files & full git history). *Realistic limitations:* passing `--allow-remote` intentionally disables loopback protection (with a loud warning); local host processes running as the same Linux user can still inspect local loopback traffic or opt-in `--log` files; `snapshots/dmidecode_memory.txt` (gitignored) must remain untracked on disk.

---

## 11. Local Web API Reference (`hwassistant/web/`)

Bound strictly to `127.0.0.1:8765` with `LoopbackSecurityMiddleware` (`Host` allow-list: `127.0.0.1`, `localhost`, `[::1]`; non-GET `Origin`/`Referer` checks; no wildcard CORS; no cookies; no OpenAPI/Swagger endpoints; `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`).

| Method & Path | Query / Body Parameters | Purpose & Response |
|---|---|---|
| `GET /health` | — | Service status, version, configured model, loopback flag, scenario count. |
| `GET /scenarios` | — | Lists `"real"` + all 11 sanitized fixture scenarios with manifest descriptions. |
| `GET /tools` | — | Catalog of all 10 typed tools (descriptions, enum args, cache class). |
| `GET /tools/{tool_name}` | `?scenario=...&bus=...` | Executes one validated read-only tool (no sudo on `real`), returning redacted output, normalized `ToolEnvelope`, and derived fields (`400` + logged on unknown tool/arg). |
| `GET /safety` | — | Static command allow-list, single `sudo -n` rule, DMI & file-read allow-lists, loopback guard status, live `BlockedAttemptLog`. |
| `GET /doctor` | `?scenario=...&check_ollama=true` | Installed/missing Linux binaries, root-only data status, loopback guard, Ollama reachability, next steps. |
| `POST /chat` | `{question, scenario, session_id, reset}` | Runs session-scoped `Orchestrator.ask()`, returning redacted answer, full `tool_trace`, `verification`, `flags`, `unknown_reasons`, `blocked_attempts`, and token/latency `telemetry`. |
| `GET /eval/latest` | — | Serves `data/eval_latest.json` with explicit in-sample caveat and `human_reviewed: false`. |
| `GET /eval/heldout` | — | Serves `data/heldout_latest.json` if present (currently the 1-question pilot) or `"not_run_yet"`. |
| `GET /eval/archive` | — | Read-only access to `data/eval_cases.yaml` catalog counts (52 total / 17 quick) and archived non-comparable mixed-config Run 1. |

---

## 12. Frontend Inspector UI & Dashboard Functionality

The React 19 + TypeScript + Vite 6 + Tailwind v4 + TanStack Query v5 Inspector UI (`frontend/`) provides five enterprise observability views and a header scenario switcher (captured below using synthetic fixture scenarios):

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

## 13. Testing Strategy, Evaluation Methodology & Measured Results

### Testing Strategy (4 Verification Tiers)
1. **Offline Automated Suite (`make test`):** **148 tests** passing in ~1.0 s across 9 test modules (`test_setup.py`, `test_safety.py`, `test_parsers_and_tools.py`, `test_hygiene_and_analysis.py`, `test_llm_ollama.py`, `test_orchestrator.py`, `test_cli.py`, `test_eval_harness.py`, `test_web_api.py`). Requires zero Ollama, zero root, zero real hardware, and zero network.
2. **Live Integration Suite (`make test-live`):** **3 `@pytest.mark.live` tests** passed in **2m 53s (`173.69 s`)** verifying live `qwen3:4b` tool calling, `laptop_2slots_1populated` RAM upgrade reasoning, and real-host NVMe storage + dual Intel/NVIDIA GPU detection.
3. **Deterministic Fixture Evaluation (`scripts/eval.py`):** 52 cases across all 11 scenarios (`data/eval_cases.yaml`); expected facts are computed deterministically from fixture tool envelopes (never LLM-judged). Stamps `config_hash` on every record, enforces strict `pass` / `raw_facts_fallback` / `timeout` / `fail` outcomes (never counting fallbacks or timeouts as model passes), checkpoints per case, and supports `--resume` with mismatch rejection.
4. **Human-Only Held-Out Evaluation (`scripts/heldout.py` -> `scripts/eval_heldout.py`):** Interactive human authoring without model exposure, run once on the frozen system.

### Measured Results

#### A. Step 5 — 5-Question Tool-Calling Smoke Test (`qwen3:4b`, `temperature=0.0`, `num_ctx=8192`)

| Mode | Valid Tool Calls | Expected Tool Selected | Skipped Tools | Thinking Leaks | p50 Latency |
|---|---:|---:|---:|---:|---:|
| `think=False` | 5 / 5 (100%) | 5 / 5 (100%) | 0 / 5 (0%) | 0 / 5 | 10,390 ms |
| `think=True` | 5 / 5 (100%) | 5 / 5 (100%) | 0 / 5 (0%) | 0 / 5 | 12,419 ms |

#### B. Step 8 — Uniform Quick Evaluation (`data/eval_latest.json`)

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

#### C. Archived Run 1 & Held-Out Pilot Status
- **Archived Run 1 (`data/eval_run1_mixed_config.json`):** Kept strictly separate (*"in-sample, fixture-derived expectations, generation settings changed mid-run, not human-reviewed"*). Cases 1–9 ran with `repeat_penalty=1.0`/unlimited `num_predict` (7/9 raw fact check, 0 leaks) and Cases 10–17 ran with `repeat_penalty=1.1`/`num_predict=1024` prior to the `done_reason=="length"` guard. Not directly comparable to the uniform run.
- **Full 52-Case × 3-Run Eval (`make eval`):** Not yet executed (estimated ~2.5–3 hours on this laptop's 4 GiB VRAM; resumable via `scripts/eval.py --resume`).
- **Held-Out Evaluation Status:** Only a **1-question pilot** has been run (`data/heldout_latest.json`, commit `30caf78`, 1/1 accurate, 0% fallback, 0% leak, `18,986.7 ms`). This pilot is **not** a complete 10+ question human-authored held-out evaluation; a blank 12-entry template is ready in `docs/HELDOUT_AUTHORING_TEMPLATE.json`.

---

## 14. Deployment, Local Installation & Independent Reproducibility

- **Offline Fresh-Clone Setup (Verified in 9–11 s):**
  ```zsh
  git clone https://github.com/SVSS13/linux-hardware-assistant.git
  cd linux-hardware-assistant
  make setup && make test && make privacy-scan
  ```
- **Live Local Deployment:** Install Ollama independently, run `ollama pull qwen3:4b`, and launch CLI (`make chat`) or Web UI (`make api` + `make web` -> `http://127.0.0.1:5173`). Zero cloud API keys or private credentials are required.
- **Full Evaluator Walkthrough:** See [docs/INTERVIEWER_EVALUATION_GUIDE.md](docs/INTERVIEWER_EVALUATION_GUIDE.md) for the complete 3-path independent evaluation guide, 14-area checklist, and 10–15 minute demo plan.

---

## 15. Known Limitations & Future Improvements

See [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md) for full details.

- **Current Limitations:** Linux-only native inspection; best-effort on VMs/ARM; local 4B model latency (~30–90 s) and occasional `num_predict=1024` thinking truncation on dense 3-tool queries; low-confidence SMBIOS board-max RAM; human setup required for `dmidecode`; in-sample quick eval (17×1) and 1-question heldout pilot rather than full 52×3 and 10+ human heldout.
- **Future Engineering Improvements:** Complete the 10+ human-authored held-out set and 52×3 full eval; benchmark newer non-thinking 4B–7B local tool-calling models (cutting latency 4–8× by eliminating internal `<think>` overhead); add optional `smartctl` / `nvme smart-log` read-only SSD health tool behind narrow allow-listing; add Playwright headless browser E2E UI tests.

---

## 16. Technical Trade-Offs & Eight Interview Talking Points

1. **Typed domain tools vs a generic "run command" tool:** Giving an LLM a shell tool with a regex denylist is structurally fragile against quoting, encoding, and flag abuse. Static argv tuples (`shell=False`) plus strict enum arguments make arbitrary execution impossible by construction; the trade-off is adding a new capability requires writing and testing a small Python tool module.
2. **Local Ollama (`qwen3:4b`) vs a hosted cloud LLM:** Local inference keeps hardware telemetry off third-party servers, works offline, and costs $0 — at the cost of higher latency (~30–90 s on 4 GiB VRAM) and weaker reasoning that requires deterministic guards (`upgrade_analysis` in code, multi-part recovery, and a grounding verifier).
3. **Narrow `sudoers.d` rule vs privileged helper daemon vs snapshot file:** Running the app as root violates least privilege; a custom setuid/daemon helper creates new attack surface. Allowing `sudo -n` on exactly `/usr/sbin/dmidecode -t memory` scopes root privilege to one read-only SMBIOS memory query, while `--dmidecode-file` supports zero-sudo environments with explicit snapshot age metadata.
4. **Grounding verifier + deterministic raw-facts fallback vs trusting LLM output:** A confident wrong hardware spec erodes trust immediately. Verifying every unit/count claim against structured numeric fields (including strict DDR `MT/s` vs `MHz` separation) and falling back to a plain raw-facts summary trades occasional stylistic polish (11.8% fallback rate) for 0.0% final hallucinated numbers.
5. **Sanitized scenario fixtures vs real-hardware-only testing:** Testing only on one laptop misses ARM SBCs, VMs without DMI, missing `lscpu`, German locales, desktop 4-slot boards, and malicious device names. Separating `CommandRunner` into `RealRunner` and `FixtureRunner` enables 148 fast (~1 s) deterministic tests across 11 scenarios while `@pytest.mark.live` validates live hardware integration.
6. **Containing small-model tool-calling failures:** Layering duplicate-call deduplication, partial multi-part tool recovery, `done_reason=="length"` untagged-thought interception, and raw-facts fallback contains every observed `qwen3:4b` failure mode transparently via `TurnFlags`.
7. **Treating tool output as untrusted data:** Stripping ANSI/control chars, fencing JSON inside `<<<UNTRUSTED_HARDWARE_DATA>>>`, AND excluding free-text hardware labels from numeric grounding defeats hardware-string prompt injections even if the model is fooled.
8. **Preventing the local Web UI from becoming an attack surface:** Binding FastAPI to `127.0.0.1` plus `LoopbackSecurityMiddleware` (`Host` allow-list, non-GET `Origin`/`Referer` checks, no wildcard CORS, no cookies, no OpenAPI docs, no `sudo` over HTTP, read-only apart from `POST /chat`) defends against browser DNS rebinding and CSRF.
