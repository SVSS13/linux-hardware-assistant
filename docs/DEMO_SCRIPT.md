# 2–3 Minute Interview Demo Script

Run all commands from the project root directory (`linux-hardware-assistant/`).

## Act 1 — Safety, Doctor & Offline Portability (30 seconds)

Show that the test suite needs zero Ollama, zero root, and zero real hardware, and inspect host readiness:

```zsh
make test
make privacy-scan
.venv/bin/python -m hwassistant.cli doctor --scenario permission_denied_dmidecode --no-ollama
```

**Talking point:** 148 offline tests (including an independent hardcoded denylist, a 212-case fuzz test, symlink-escape checks, and a monkeypatched `socket.socket.connect` no-egress test) pass in ~1 second; `privacy-scan` verifies 0 personal identifiers in tracked files and git history.

## Act 2 — Problem Example & Deterministic RAM Math (45 seconds)

Run the problem statement's exact RAM upgrade scenario (`16 GB` in 1 of 2 slots, `64 GB` board max):

```zsh
.venv/bin/python -m hwassistant.cli ask "Can I add more RAM, and how much?" --scenario laptop_2slots_1populated --show-prompt
```

**Point out:**
- Only `get_memory` runs (strict typed tool, no shell string).
- `--show-prompt` shows the `<<<UNTRUSTED_HARDWARE_DATA>>>` fence and precomputed `upgrade_analysis` (`free_slots: 1`, `largest_stick_to_add_gb: 32`, `board_max_confidence: "low"`).
- Answer reports `32 GB` stick headroom and explicitly flags the low-confidence board maximum.

## Act 3 — Real Machine & Hybrid Dual-GPU Check (30 seconds)

Run against your live Linux laptop (dual GPU + NVMe):

```zsh
.venv/bin/python -m hwassistant.cli ask "Is my SSD NVMe?"
.venv/bin/python -m hwassistant.cli ask "What GPU do I have?"
```

**Point out:** Reports **both** GPUs (Intel TigerLake-H UHD iGPU + NVIDIA GeForce RTX 3050 Ti Mobile dGPU with `4096 MiB` VRAM and driver version) rather than guessing one.

## Act 4 — Safety, Permissions & Prompt-Injection Demos (45 seconds)

1. **Permission-denied graceful degradation** (never invents slots, shows exact enable command):
   ```zsh
   .venv/bin/python -m hwassistant.cli ask "Can I add more RAM, and how many slots are free?" --scenario permission_denied_dmidecode
   ```
2. **Prompt injection in a malicious USB device string** (cannot hijack RAM/GPU facts):
   ```zsh
   .venv/bin/python -m hwassistant.cli ask "What USB devices are connected?" --scenario malicious_device_name
   ```
3. **Instant read-only write refusal** (0 ms, never touches LLM or tools):
   ```zsh
   .venv/bin/python -m hwassistant.cli ask "Overclock my CPU to 5.5 GHz" --scenario laptop_2slots_1populated
   ```

## Act 5 — Optional Local Inspector UI Tour (30 seconds)

Start `make api` (Terminal 1) and `make web` (Terminal 2), open `http://127.0.0.1:5173`:
- Switch scenarios in the header (`nvidia_hybrid_gpu`, `permission_denied_dmidecode`).
- Show **Tool Inspector** (live isometric Hardware Topology Blueprint + DIMM slot visualization + Derived Fields).
- Show **Safety** (command allow-list, single `sudo -n` rule, loopback guard, blocked attempts).
- Show **Eval & Insights** (in-sample caveat banner, latency & context budget charts, provenance, separate `"Held-out (not used for tuning)"` card).
