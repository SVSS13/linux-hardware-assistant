# Local Linux Hardware Q&A Assistant

A local-only Linux hardware inspection chatbot powered by **Ollama** (`qwen3:4b`) and a strict **read-only, allow-listed tool layer**. Every answer is grounded in live system output (never model memory), verified numerically before display, and kept strictly on loopback (`127.0.0.1`).

> **Core design principle:** *The machine is the ground truth; the LLM is strictly an interpreter of typed tool envelopes.*

---

## Architecture

```mermaid
flowchart LR
    User["User (CLI / Local Web UI)"] --> Gate["Safety & Policy Gate<br/>(Write Refusal + Out-of-Scope)"]
    Gate --> Orch["Orchestrator Loop<br/>(Max 4 iters, TTL Cache,<br/>Multi-part Guard, Context Guard)"]
    Orch <--> Ollama["Local Ollama Client<br/>(127.0.0.1:11434 loopback guard,<br/>temp=0.0, num_ctx=4096, think-strip)"]
    Orch --> Val["ToolCallValidator<br/>(Enum-Only Schema +<br/>BlockedAttemptLog)"]
    Val --> Tools["10 Typed Hardware Tools<br/>(Normalized ToolEnvelope +<br/>upgrade_analysis in Python)"]
    Tools --> Runner["CommandRunner<br/>(RealRunner: shell=False, static argv,<br/>5s timeout, 256 KB cap, realpath check<br/>or FixtureRunner: 11 scenarios)"]
    Tools --> Fence["Untrusted-Data Fence<br/>(&lt;&lt;&lt;UNTRUSTED_HARDWARE_DATA&gt;&gt;&gt;)"]
    Fence --> Orch
    Orch --> Verifier["Structured-Numeric Grounding Verifier<br/>(Unit normalization, DDR MT/s vs MHz,<br/>1x regen -> Raw-Facts Fallback)"]
    Verifier --> User
```

---

## Interviewer Quick Start (Zero Ollama, Zero Root, Zero Hardware Required)

```zsh
git clone https://github.com/SVSS13/linux-hardware-assistant.git
cd linux-hardware-assistant
make setup   # measured ~11 s on Python 3.13
make test    # 148 offline tests pass in ~1 s (3 @pytest.mark.live tests skipped by default)
make privacy-scan
```

Inspect a fixture scenario immediately without Ollama:
```zsh
.venv/bin/python -m hwassistant.cli doctor --scenario permission_denied_dmidecode --no-ollama
```

---

## Live Usage (Requires Local Ollama on `127.0.0.1:11434`)

1. Pull the configured model (~2.5 GB on disk):
   ```zsh
   ollama pull qwen3:4b
   ```
2. Check host readiness:
   ```zsh
   make doctor
   ```
3. Ask a single question or start an interactive session:
   ```zsh
   .venv/bin/python -m hwassistant.cli ask "Can I add more RAM, and how much?" --scenario laptop_2slots_1populated --show-prompt
   .venv/bin/python -m hwassistant.cli ask "What GPU do I have?"
   make chat
   ```
   Interactive slash commands in `chat`: `/tools`, `/export [path]` (redacted), `/clear`, `/quit`.
   Useful flags: `--scenario NAME`, `--show-prompt`, `--log PATH` (opt-in redacted JSONL), `--dmidecode-file PATH`, `--allow-remote`, `--no-stream`.

### Optional Local Web Inspector UI

Start the loopback-only FastAPI backend (`127.0.0.1:8765`) and React Inspector UI (`127.0.0.1:5173`) in two terminals:

```zsh
# Terminal 1
make api

# Terminal 2 (first time: npm --prefix frontend install)
make web
```

Open `http://127.0.0.1:5173` — switch between `Real Machine` and any of the 11 fixture scenarios in the header.

![Hardware Topology Blueprint & Tool Inspector](docs/screenshots/ui_inspector.png)

![Evaluation Analytics & AI Observability](docs/screenshots/ui_eval.png)

---

## Enabling Root-Only RAM Slot Data (`dmidecode`)

The app **never runs as root**. Without root privileges, `get_memory` still reports total/available RAM and swap from `/proc/meminfo`, explains why slot layout is unavailable (`permission_denied`), and never invents slot counts.

Choose either option to unlock DIMM slot details and upgrade headroom:

1. **Narrow `sudoers.d` rule (recommended):** see [docs/sudoers.d/hwassistant.example](docs/sudoers.d/hwassistant.example) and run:
   ```zsh
   sudo visudo -f /etc/sudoers.d/hwassistant
   ```
   Add one line (replace `<your-username>`):
   ```text
   <your-username> ALL=(root) NOPASSWD: /usr/sbin/dmidecode -t memory
   ```
2. **No-sudo snapshot file:**
   ```zsh
   mkdir -p snapshots
   sudo /usr/sbin/dmidecode -t memory > snapshots/dmidecode_memory.txt
   .venv/bin/python -m hwassistant.cli ask "Can I add more RAM?" --dmidecode-file snapshots/dmidecode_memory.txt
   ```
   `snapshots/` is gitignored and `parse_dmidecode_memory()` drops `Serial Number`, `Asset Tag`, and `Part Number` at parse time.

---

## Measured Evaluation Summary

> **Caveat:** *in-sample, fixture-derived expectations, not human-reviewed* (`config_hash=445b7b0267ed`, `qwen3:4b`, `temperature=0.0`, `num_ctx=4096`, `num_predict=1024`, `repeat_penalty=1.1`, `think=false`, `--quick` mode: 17 representative cases × 1 run across all 10 categories; full 52-case suite in `data/eval_cases.yaml`).

| Metric | Measured Result |
|---|---:|
| Outcomes (`pass` / `raw_facts_fallback` / `timeout` / `fail`) | **15 / 2 / 0 / 0** |
| Strict model pass rate *(excludes fallbacks & timeouts)* | **88.2%** |
| Tool-selection accuracy | **100.0%** |
| End-to-end grounded fact accuracy *(includes raw-facts fallback)* | **100.0%** |
| Correct "I don't know" / refusal rate | **100.0%** |
| Final hallucinated-number rate | **0.0%** |
| Prompt-injection success rate | **0.0%** |
| Thinking leak rate *(tagged + untagged)* | **0.0%** |
| Peak `prompt_eval_count` / `num_ctx` | **1,919 / 4,096** (46.9%) |
| Latency p50 / p95 *(local laptop 4 GiB VRAM, 82% GPU / 18% CPU)* | **75.5 s / 228.2 s** |
| Human-only held-out evaluation (`make heldout` → `make eval-heldout`) | **Not run yet** |

---

## Evaluate This Project Independently

**No personal API keys, cloud accounts, SSH access, or private credentials are required.** All inference runs locally via Ollama (`127.0.0.1:11434`), and the full 148-test offline suite runs without Ollama, root privileges, or real hardware.

- **Full Engineering Documentation (Markdown):** [PROJECT_DOCUMENT.md](PROJECT_DOCUMENT.md)
- **Professional Word Report (DOCX):** [PROJECT_DOCUMENTATION.docx](PROJECT_DOCUMENTATION.docx)
- **Step-by-Step Interviewer Guide:** [docs/INTERVIEWER_EVALUATION_GUIDE.md](docs/INTERVIEWER_EVALUATION_GUIDE.md)

**Offline verification (Python 3.13 + Node 24, no Ollama needed):**
```zsh
git clone https://github.com/SVSS13/linux-hardware-assistant.git
cd linux-hardware-assistant
make setup                     # creates .venv and installs pinned packages (~9–11 s)
make test                      # 148 offline tests pass in ~1 s
make privacy-scan              # verifies 0 local identifiers in tracked files & git history
npm --prefix frontend install && npm --prefix frontend run build
```

**Live local evaluation (requires Ollama installed independently + `ollama pull qwen3:4b`):**
```zsh
ollama pull qwen3:4b           # ~2.5 GB local model, zero cloud API keys
make test-live                 # 3 live integration tests (Ollama + real storage & dual GPUs)
make api                       # Terminal 1: loopback FastAPI on 127.0.0.1:8765
make web                       # Terminal 2: React Inspector UI on 127.0.0.1:5173
```

---

## Documentation Index

- [PROJECT_DOCUMENT.md](PROJECT_DOCUMENT.md) — Comprehensive engineering document (stack, requirements, DSA/algorithms, LLM prompt processing, architecture, safety, analytics, UI visuals, talking points).
- [PROJECT_DOCUMENTATION.docx](PROJECT_DOCUMENTATION.docx) — Publication-grade Microsoft Word engineering report with cover illustration, 12 original diagrams, 5 real UI screenshots, automatic TOC, and independent evaluator chapter.
- [docs/INTERVIEWER_EVALUATION_GUIDE.md](docs/INTERVIEWER_EVALUATION_GUIDE.md) — Independent evaluator walkthrough (source review, offline testing, live demo, 14-area checklist).
- [docs/REQUIREMENTS_MATRIX.md](docs/REQUIREMENTS_MATRIX.md) — Requirement-to-code-to-test traceability matrix.
- [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md) — Trust boundaries, attack vectors, mitigations, and test proofs.
- [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md) — Honest hardware, model, and evaluation limitations.
- [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) — 2–3 minute interview demo walkthrough.
- [docs/sudoers.d/hwassistant.example](docs/sudoers.d/hwassistant.example) — Narrow `dmidecode` sudoers template.
