#!/usr/bin/env python3
"""Generate high-DPI vector-style architecture and cover diagrams for PROJECT_DOCUMENTATION.docx.

Renders crisp custom SVGs at 2x device scale factor using headless Chromium into
docs/diagrams/*.png. Uses a workspace-local temporary profile directory that is
always removed on exit.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "docs" / "diagrams"
CHROMIUM = shutil.which("chromium") or shutil.which("google-chrome") or "/usr/bin/chromium"

FONT_SANS = "Inter, 'Liberation Sans', 'DejaVu Sans', Arial, sans-serif"
FONT_MONO = "'DejaVu Sans Mono', 'Liberation Mono', monospace"

COMMON_DEFS = """
  <defs>
    <marker id="arrow-slate" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#475569"/>
    </marker>
    <marker id="arrow-blue" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#2563EB"/>
    </marker>
    <marker id="arrow-cyan" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#0891B2"/>
    </marker>
    <marker id="arrow-emerald" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#059669"/>
    </marker>
    <marker id="arrow-amber" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#D97706"/>
    </marker>
    <marker id="arrow-rose" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#DC2626"/>
    </marker>
    <marker id="arrow-violet" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#7C3AED"/>
    </marker>
    <filter id="card-shadow" x="-4%" y="-4%" width="108%" height="112%">
      <feDropShadow dx="0" dy="2" stdDeviation="3" flood-color="#0F172A" flood-opacity="0.08"/>
    </filter>
    <linearGradient id="navy-bar" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#0B1220"/>
      <stop offset="65%" stop-color="#0F1D3A"/>
      <stop offset="100%" stop-color="#1E293B"/>
    </linearGradient>
    <linearGradient id="cyan-grad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0891B2"/>
      <stop offset="100%" stop-color="#2563EB"/>
    </linearGradient>
    <linearGradient id="cover-bg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#070D19"/>
      <stop offset="55%" stop-color="#0D1930"/>
      <stop offset="100%" stop-color="#111C38"/>
    </linearGradient>
    <linearGradient id="pcb-grad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0F2038"/>
      <stop offset="100%" stop-color="#0A1526"/>
    </linearGradient>
    <linearGradient id="ai-core-grad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#1E1B4B"/>
      <stop offset="100%" stop-color="#0F2942"/>
    </linearGradient>
  </defs>
"""


def wrap_svg(width: int, height: int, body: str, dark: bool = False) -> str:
    bg = "#070D19" if dark else "#FFFFFF"
    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8"/>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{ width: {width}px; height: {height}px; overflow: hidden; background: {bg}; }}
  svg {{ display: block; width: {width}px; height: {height}px; font-family: {FONT_SANS}; }}
  .mono {{ font-family: {FONT_MONO}; }}
</style>
</head>
<body>
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">
{COMMON_DEFS}
{body}
</svg>
</body>
</html>"""


def header_banner(width: int, title: str, subtitle: str, badge: str) -> str:
    return f"""
  <rect x="0" y="0" width="{width}" height="{74}" fill="url(#navy-bar)"/>
  <rect x="0" y="71" width="{width}" height="3" fill="url(#cyan-grad)"/>
  <text x="28" y="33" fill="#F8FAFC" font-size="20" font-weight="700" letter-spacing="0.2">{title}</text>
  <text x="28" y="55" fill="#94A3B8" font-size="12.5" font-weight="400">{subtitle}</text>
  <rect x="{width - 246}" y="20" width="218" height="32" rx="16" fill="#0E2A47" stroke="#22D3EE" stroke-width="1.2"/>
  <text x="{width - 137}" y="40" text-anchor="middle" fill="#67E8F9" font-size="11" font-weight="600" class="mono">{badge}</text>
"""


# ---------------------------------------------------------------------------
# 00: COVER ILLUSTRATION — Motherboard Hardware + Local AI Inference Engine
# ---------------------------------------------------------------------------
def svg_00_cover() -> tuple[int, int, str]:
    w, h = 1160, 560
    # Subtle circuit grid lines
    grid_lines = []
    for gx in range(40, w, 40):
        grid_lines.append(f'<line x1="{gx}" y1="0" x2="{gx}" y2="{h}" stroke="#1E293B" stroke-width="0.6" opacity="0.45"/>')
    for gy in range(40, h, 40):
        grid_lines.append(f'<line x1="0" y1="{gy}" x2="{w}" y2="{gy}" stroke="#1E293B" stroke-width="0.6" opacity="0.45"/>')
    grid = "\n".join(grid_lines)

    body = f"""
  <rect x="0" y="0" width="{w}" height="{h}" rx="14" fill="url(#cover-bg)"/>
  {grid}

  <!-- Outer technical border -->
  <rect x="14" y="14" width="{w - 28}" height="{h - 28}" rx="10" fill="none" stroke="#1E3A5F" stroke-width="1.5"/>

  <!-- Left panel: Linux Hardware Motherboard PCB -->
  <rect x="40" y="42" width="600" height="476" rx="12" fill="url(#pcb-grad)" stroke="#22D3EE" stroke-width="1.6"/>
  <rect x="40" y="42" width="600" height="36" rx="12" fill="#102945"/>
  <rect x="40" y="66" width="600" height="12" fill="#102945"/>
  <circle cx="62" cy="60" r="5" fill="#22D3EE"/>
  <text x="78" y="65" fill="#E2E8F0" font-size="13.5" font-weight="700" class="mono">LINUX HOST MOTHERBOARD · READ-ONLY HARDWARE TELEMETRY</text>

  <!-- PCB circuit traces -->
  <path d="M 245 205 L 330 205 L 330 165 L 368 165" fill="none" stroke="#22D3EE" stroke-width="2" opacity="0.65"/>
  <path d="M 245 225 L 316 225 L 316 245 L 368 245" fill="none" stroke="#38BDF8" stroke-width="2" opacity="0.5"/>
  <path d="M 155 280 L 155 340" fill="none" stroke="#8B5CF6" stroke-width="2.2" opacity="0.75"/>
  <path d="M 195 280 L 195 320 L 395 320 L 395 352" fill="none" stroke="#10B981" stroke-width="2" opacity="0.75"/>
  <circle cx="330" cy="205" r="3.5" fill="#22D3EE"/>
  <circle cx="316" cy="225" r="3.5" fill="#38BDF8"/>
  <circle cx="195" cy="320" r="3.5" fill="#10B981"/>

  <!-- CPU Socket -->
  <rect x="70" y="106" width="175" height="174" rx="10" fill="#0B192C" stroke="#38BDF8" stroke-width="2"/>
  <rect x="86" y="122" width="143" height="142" rx="7" fill="#122642" stroke="#0EA5E9" stroke-width="1.2"/>
  <!-- CPU Pins -->
  <rect x="112" y="148" width="91" height="90" rx="6" fill="#0B172A" stroke="#22D3EE" stroke-width="1.8"/>
  <text x="157" y="182" text-anchor="middle" fill="#67E8F9" font-size="16" font-weight="700" class="mono">CPU</text>
  <text x="157" y="202" text-anchor="middle" fill="#CBD5E1" font-size="11" class="mono">x86_64 / ARM</text>
  <text x="157" y="218" text-anchor="middle" fill="#94A3B8" font-size="10" class="mono">lscpu · /proc</text>
  <text x="157" y="256" text-anchor="middle" fill="#38BDF8" font-size="10" font-weight="600" class="mono">AVX2 · AES · VT-x</text>

  <!-- RAM DIMM Slots -->
  <rect x="368" y="106" width="244" height="174" rx="10" fill="#0B192C" stroke="#22D3EE" stroke-width="1.6"/>
  <text x="384" y="129" fill="#67E8F9" font-size="12.5" font-weight="700" class="mono">MEMORY SUBSYSTEM (SMBIOS)</text>
  <!-- Slot 1 Populated -->
  <rect x="384" y="144" width="212" height="46" rx="6" fill="#0E3449" stroke="#22D3EE" stroke-width="1.5"/>
  <rect x="394" y="154" width="22" height="26" rx="2" fill="#22D3EE" opacity="0.85"/>
  <rect x="422" y="154" width="22" height="26" rx="2" fill="#22D3EE" opacity="0.85"/>
  <rect x="450" y="154" width="22" height="26" rx="2" fill="#22D3EE" opacity="0.85"/>
  <text x="484" y="164" fill="#F8FAFC" font-size="11.5" font-weight="700" class="mono">DIMM A · 16 GB</text>
  <text x="484" y="180" fill="#A5F3FC" font-size="10" class="mono">DDR4 · 3200 MT/s</text>
  <!-- Slot 2 Free -->
  <rect x="384" y="202" width="212" height="42" rx="6" fill="#0A1829" stroke="#475569" stroke-width="1.3" stroke-dasharray="5,4"/>
  <text x="490" y="227" text-anchor="middle" fill="#94A3B8" font-size="9.8" class="mono">DIMM B · EMPTY SLOT (UPGRADEABLE)</text>
  <text x="384" y="266" fill="#94A3B8" font-size="10" class="mono">/proc/meminfo + dmidecode -t memory</text>

  <!-- GPU Card (Dual Hybrid iGPU + dGPU) -->
  <rect x="70" y="340" width="275" height="148" rx="10" fill="#0B192C" stroke="#8B5CF6" stroke-width="1.8"/>
  <text x="86" y="365" fill="#C4B5FD" font-size="12.5" font-weight="700" class="mono">HYBRID GPU (PCIe + DRM)</text>
  <rect x="86" y="378" width="114" height="66" rx="6" fill="#1E1B4B" stroke="#818CF8" stroke-width="1.2"/>
  <text x="143" y="402" text-anchor="middle" fill="#E0E7FF" font-size="11.5" font-weight="700" class="mono">iGPU</text>
  <text x="143" y="418" text-anchor="middle" fill="#A5B4FC" font-size="9.5" class="mono">Intel / AMD</text>
  <text x="143" y="433" text-anchor="middle" fill="#94A3B8" font-size="9" class="mono">lspci / drm</text>
  <rect x="212" y="378" width="118" height="66" rx="6" fill="#241547" stroke="#A78BFA" stroke-width="1.4"/>
  <text x="271" y="402" text-anchor="middle" fill="#F5F3FF" font-size="11.5" font-weight="700" class="mono">dGPU (VRAM)</text>
  <text x="271" y="418" text-anchor="middle" fill="#C4B5FD" font-size="9.5" class="mono">NVIDIA RTX</text>
  <text x="271" y="433" text-anchor="middle" fill="#94A3B8" font-size="9" class="mono">nvidia-smi</text>
  <text x="86" y="472" fill="#94A3B8" font-size="10" class="mono">82% GPU / 18% CPU local offload</text>

  <!-- M.2 NVMe Storage + Sensors/Battery -->
  <rect x="368" y="340" width="244" height="148" rx="10" fill="#0B192C" stroke="#10B981" stroke-width="1.6"/>
  <text x="384" y="365" fill="#6EE7B7" font-size="12.5" font-weight="700" class="mono">M.2 NVMe &amp; SENSORS</text>
  <rect x="384" y="378" width="212" height="44" rx="6" fill="#0B2E26" stroke="#10B981" stroke-width="1.3"/>
  <text x="398" y="398" fill="#ECFDF5" font-size="11.5" font-weight="700" class="mono">NVMe SSD · ROTA=0</text>
  <text x="398" y="414" fill="#6EE7B7" font-size="9.5" class="mono">lsblk -J -b (no SERIAL/WWN)</text>
  <rect x="384" y="432" width="100" height="38" rx="5" fill="#0F2622" stroke="#34D399" stroke-width="1"/>
  <text x="434" y="455" text-anchor="middle" fill="#A7F3D0" font-size="10" class="mono">hwmon °C</text>
  <rect x="496" y="432" width="100" height="38" rx="5" fill="#0F2622" stroke="#34D399" stroke-width="1"/>
  <text x="546" y="455" text-anchor="middle" fill="#A7F3D0" font-size="10" class="mono">BAT / NET</text>

  <!-- Center Bus Bridge (Allow-Listed Read-Only Boundary) -->
  <line x1="640" y1="210" x2="736" y2="210" stroke="#22D3EE" stroke-width="3" marker-end="url(#arrow-cyan)"/>
  <line x1="736" y1="348" x2="640" y2="348" stroke="#8B5CF6" stroke-width="3" marker-end="url(#arrow-violet)"/>
  <rect x="650" y="232" width="76" height="96" rx="8" fill="#0E223D" stroke="#38BDF8" stroke-width="1.4"/>
  <text x="688" y="258" text-anchor="middle" fill="#67E8F9" font-size="10" font-weight="700" class="mono">10 TYPED</text>
  <text x="688" y="274" text-anchor="middle" fill="#67E8F9" font-size="10" font-weight="700" class="mono">TOOLS</text>
  <line x1="662" y1="286" x2="714" y2="286" stroke="#1E3A5F" stroke-width="1"/>
  <text x="688" y="303" text-anchor="middle" fill="#CBD5E1" font-size="9" class="mono">shell=False</text>
  <text x="688" y="317" text-anchor="middle" fill="#34D399" font-size="9" class="mono">PII-Free</text>

  <!-- Right panel: Local AI Inference & Verification Engine -->
  <rect x="740" y="42" width="380" height="476" rx="12" fill="url(#ai-core-grad)" stroke="#3B82F6" stroke-width="1.8"/>
  <rect x="740" y="42" width="380" height="36" rx="12" fill="#172554"/>
  <rect x="740" y="66" width="380" height="12" fill="#172554"/>
  <circle cx="762" cy="60" r="5" fill="#10B981"/>
  <text x="778" y="65" fill="#E2E8F0" font-size="13.5" font-weight="700" class="mono">LOCAL AI INFERENCE CORE</text>

  <!-- Loopback Pill -->
  <rect x="766" y="96" width="328" height="34" rx="17" fill="#062820" stroke="#10B981" stroke-width="1.3"/>
  <text x="930" y="117" text-anchor="middle" fill="#6EE7B7" font-size="11.5" font-weight="700" class="mono">127.0.0.1:11434 · ZERO CLOUD EGRESS</text>

  <!-- Ollama Box -->
  <rect x="766" y="148" width="328" height="114" rx="10" fill="#0D1E3A" stroke="#3B82F6" stroke-width="1.5"/>
  <text x="784" y="174" fill="#93C5FD" font-size="13" font-weight="700">Ollama Local Runtime · qwen3:4b</text>
  <text x="784" y="196" fill="#CBD5E1" font-size="11" class="mono">4.0B Q4_K_M · temp=0.0 · num_ctx=4096</text>
  <text x="784" y="216" fill="#CBD5E1" font-size="11" class="mono">num_predict=1024 · repeat_penalty=1.1</text>
  <text x="784" y="236" fill="#67E8F9" font-size="11" class="mono">/no_think + strip_thinking_text()</text>

  <!-- Grounding Verifier Box -->
  <rect x="766" y="280" width="328" height="104" rx="10" fill="#0F2937" stroke="#22D3EE" stroke-width="1.5"/>
  <text x="784" y="305" fill="#67E8F9" font-size="13" font-weight="700">Orchestrator &amp; Grounding Verifier</text>
  <text x="784" y="327" fill="#CBD5E1" font-size="11" class="mono">• Untrusted-Data Fence (&lt;&lt;&lt;...&gt;&gt;&gt;)</text>
  <text x="784" y="346" fill="#CBD5E1" font-size="11" class="mono">• Structured Numeric + DDR MT/s Check</text>
  <text x="784" y="365" fill="#34D399" font-size="11" class="mono">• 1x Regen -&gt; Raw-Facts Fallback (0% Halluc.)</text>

  <!-- Interfaces Box -->
  <rect x="766" y="402" width="156" height="92" rx="8" fill="#111C38" stroke="#6366F1" stroke-width="1.3"/>
  <text x="844" y="428" text-anchor="middle" fill="#C7D2FE" font-size="12" font-weight="700">Typer + Rich CLI</text>
  <text x="844" y="448" text-anchor="middle" fill="#94A3B8" font-size="10.5" class="mono">ask / chat / doctor</text>
  <text x="844" y="466" text-anchor="middle" fill="#67E8F9" font-size="10" class="mono">Streaming Primary UI</text>

  <rect x="938" y="402" width="156" height="92" rx="8" fill="#111C38" stroke="#0EA5E9" stroke-width="1.3"/>
  <text x="1016" y="428" text-anchor="middle" fill="#BAE6FD" font-size="12" font-weight="700">Inspector Web UI</text>
  <text x="1016" y="448" text-anchor="middle" fill="#94A3B8" font-size="10.5" class="mono">FastAPI + React 19</text>
  <text x="1016" y="466" text-anchor="middle" fill="#67E8F9" font-size="10" class="mono">127.0.0.1:8765 / :5173</text>
"""
    return w, h, wrap_svg(w, h, body, dark=True)


# ---------------------------------------------------------------------------
# 01: SYSTEM ARCHITECTURE DIAGRAM
# ---------------------------------------------------------------------------
def svg_01_system_architecture() -> tuple[int, int, str]:
    w, h = 1200, 680
    body = f"""
  <rect x="0" y="0" width="{w}" height="{h}" fill="#F8FAFC"/>
  {header_banner(w, "1. End-to-End System Architecture", "Three-tier privacy-preserving architecture: Presentation · Orchestration & Grounding · Sandboxed Hardware Tools", "LAYERED · LOCAL-ONLY")}

  <!-- Layer 1: Presentation -->
  <rect x="28" y="96" width="1144" height="122" rx="10" fill="#EFF6FF" stroke="#93C5FD" stroke-width="1.5"/>
  <text x="46" y="119" fill="#1E3A8A" font-size="13" font-weight="700">LAYER 1 · PRESENTATION &amp; OBSERVABILITY INTERFACES (THIN ADAPTERS — ZERO DUPLICATED CORE LOGIC)</text>

  <rect x="46" y="132" width="350" height="72" rx="8" fill="#FFFFFF" stroke="#2563EB" stroke-width="1.4" filter="url(#card-shadow)"/>
  <text x="64" y="155" fill="#0F172A" font-size="13" font-weight="700">Primary CLI (hwassistant/cli.py)</text>
  <text x="64" y="174" fill="#475569" font-size="11" class="mono">Typer + Rich · ask / chat / doctor</text>
  <text x="64" y="191" fill="#0284C7" font-size="10.5">Live spinners, streaming, /tools, /export, --scenario</text>

  <rect x="424" y="132" width="350" height="72" rx="8" fill="#FFFFFF" stroke="#0891B2" stroke-width="1.4" filter="url(#card-shadow)"/>
  <text x="442" y="155" fill="#0F172A" font-size="13" font-weight="700">Local Web API (hwassistant/web/api.py)</text>
  <text x="442" y="174" fill="#475569" font-size="11" class="mono">FastAPI · 127.0.0.1:8765 · 10 endpoints</text>
  <text x="442" y="191" fill="#0891B2" font-size="10.5">LoopbackSecurityMiddleware (Host/Origin, no CORS *)</text>

  <rect x="802" y="132" width="350" height="72" rx="8" fill="#FFFFFF" stroke="#7C3AED" stroke-width="1.4" filter="url(#card-shadow)"/>
  <text x="820" y="155" fill="#0F172A" font-size="13" font-weight="700">Inspector Web UI (frontend/)</text>
  <text x="820" y="174" fill="#475569" font-size="11" class="mono">React 19 + TS + Tailwind + TanStack Query</text>
  <text x="820" y="191" fill="#6D28D9" font-size="10.5">5 pages · Scenario Switcher · Lazy SVG Topology &amp; Charts</text>

  <line x1="802" y1="168" x2="778" y2="168" stroke="#0891B2" stroke-width="2" marker-end="url(#arrow-cyan)"/>

  <!-- Layer 2: Orchestration + Local LLM -->
  <rect x="28" y="246" width="760" height="178" rx="10" fill="#F0FDFA" stroke="#5EEAD4" stroke-width="1.5"/>
  <text x="46" y="270" fill="#115E59" font-size="13" font-weight="700">LAYER 2 · ORCHESTRATION, GUARDING &amp; GROUNDING (hwassistant/orchestrator/)</text>

  <rect x="46" y="284" width="170" height="122" rx="8" fill="#FFFFFF" stroke="#0D9488" stroke-width="1.3" filter="url(#card-shadow)"/>
  <text x="58" y="306" fill="#0F172A" font-size="12" font-weight="700">Pre-LLM Policy Gate</text>
  <text x="58" y="325" fill="#475569" font-size="10.5">• Write refusal (0 ms)</text>
  <text x="58" y="343" fill="#475569" font-size="10.5">• Out-of-scope check</text>
  <text x="58" y="361" fill="#475569" font-size="10.5">• Context budget</text>
  <text x="58" y="379" fill="#0D9488" font-size="10" class="mono">&lt;= 3,072 tokens</text>

  <rect x="230" y="284" width="180" height="122" rx="8" fill="#FFFFFF" stroke="#0284C7" stroke-width="1.3" filter="url(#card-shadow)"/>
  <text x="242" y="306" fill="#0F172A" font-size="12" font-weight="700">Bounded Tool Loop</text>
  <text x="242" y="325" fill="#475569" font-size="10.5">• Max 4 iterations</text>
  <text x="242" y="343" fill="#475569" font-size="10.5">• Same-turn dedup</text>
  <text x="242" y="361" fill="#475569" font-size="10.5">• Multi-part recovery</text>
  <text x="242" y="379" fill="#0284C7" font-size="10" class="mono">TTL Cache (1h / 15s)</text>

  <rect x="424" y="284" width="166" height="122" rx="8" fill="#FFFFFF" stroke="#D97706" stroke-width="1.3" filter="url(#card-shadow)"/>
  <text x="436" y="306" fill="#0F172A" font-size="12" font-weight="700">Sanitizer &amp; Fence</text>
  <text x="436" y="325" fill="#475569" font-size="10.5">• Strip ANSI / ctrl</text>
  <text x="436" y="343" fill="#475569" font-size="10.5">• Neutralize &lt;&lt;&lt;/&gt;&gt;&gt;</text>
  <text x="436" y="361" fill="#475569" font-size="10.5">• Length cap</text>
  <text x="436" y="379" fill="#B45309" font-size="10" class="mono">UNTRUSTED_DATA</text>

  <rect x="604" y="284" width="168" height="122" rx="8" fill="#FFFFFF" stroke="#059669" stroke-width="1.3" filter="url(#card-shadow)"/>
  <text x="616" y="306" fill="#0F172A" font-size="12" font-weight="700">Grounding Verifier</text>
  <text x="616" y="325" fill="#475569" font-size="10.5">• Numeric/unit check</text>
  <text x="616" y="343" fill="#475569" font-size="10.5">• DDR MT/s vs MHz</text>
  <text x="616" y="361" fill="#475569" font-size="10.5">• Truncated-thought</text>
  <text x="616" y="379" fill="#059669" font-size="10" class="mono">1x Regen -&gt; Fallback</text>

  <!-- Right side of Layer 2: Local Ollama -->
  <rect x="810" y="246" width="362" height="178" rx="10" fill="#F5F3FF" stroke="#C4B5FD" stroke-width="1.5"/>
  <text x="828" y="270" fill="#4C1D95" font-size="13" font-weight="700">LOCAL LLM RUNTIME (LOOPBACK ONLY)</text>

  <rect x="828" y="284" width="326" height="122" rx="8" fill="#FFFFFF" stroke="#7C3AED" stroke-width="1.5" filter="url(#card-shadow)"/>
  <text x="844" y="308" fill="#0F172A" font-size="13" font-weight="700">OllamaClient -&gt; Ollama 0.30.5 (qwen3:4b)</text>
  <text x="844" y="328" fill="#475569" font-size="11" class="mono">POST http://127.0.0.1:11434/api/chat</text>
  <text x="844" y="348" fill="#475569" font-size="11">• Direct httpx (no LangChain) + Loopback Guard</text>
  <text x="844" y="366" fill="#475569" font-size="11">• temp=0.0, num_ctx=4096, num_predict=1024</text>
  <text x="844" y="384" fill="#6D28D9" font-size="10.5" class="mono">• /no_think + strip_thinking_text() · 0% Cloud</text>

  <!-- Arrows Layer 1 <-> Layer 2 -->
  <line x1="220" y1="204" x2="220" y2="246" stroke="#2563EB" stroke-width="2" marker-end="url(#arrow-blue)"/>
  <line x1="598" y1="204" x2="598" y2="246" stroke="#0891B2" stroke-width="2" marker-end="url(#arrow-cyan)"/>
  <line x1="788" y1="335" x2="810" y2="335" stroke="#7C3AED" stroke-width="2" marker-end="url(#arrow-violet)"/>
  <line x1="810" y1="360" x2="788" y2="360" stroke="#7C3AED" stroke-width="2" marker-end="url(#arrow-violet)"/>

  <!-- Layer 3: Safety & Tool Layer -->
  <rect x="28" y="454" width="1144" height="200" rx="10" fill="#FEF2F2" stroke="#FCA5A5" stroke-width="1.5"/>
  <text x="46" y="478" fill="#991B1B" font-size="13" font-weight="700">LAYER 3 · SAFETY, PARSING &amp; HARDWARE DISCOVERY (~60% OF CODEBASE · hwassistant/safety/ + tools/ + parsers/)</text>

  <rect x="46" y="492" width="252" height="144" rx="8" fill="#FFFFFF" stroke="#DC2626" stroke-width="1.4" filter="url(#card-shadow)"/>
  <text x="62" y="515" fill="#0F172A" font-size="12.5" font-weight="700">ToolCallValidator &amp; Registry</text>
  <text x="62" y="535" fill="#475569" font-size="10.5">• Immutable MappingProxyType</text>
  <text x="62" y="553" fill="#475569" font-size="10.5">• 10 static argv tuples (shell=False)</text>
  <text x="62" y="571" fill="#475569" font-size="10.5">• Enum-only args (no free text)</text>
  <text x="62" y="589" fill="#475569" font-size="10.5">• Realpath symlink-escape check</text>
  <text x="62" y="611" fill="#DC2626" font-size="10" class="mono">BlockedAttemptLog (deque 200)</text>

  <rect x="318" y="492" width="286" height="144" rx="8" fill="#FFFFFF" stroke="#EA580C" stroke-width="1.4" filter="url(#card-shadow)"/>
  <text x="334" y="515" fill="#0F172A" font-size="12.5" font-weight="700">10 Typed Tools &amp; Pure Parsers</text>
  <text x="334" y="535" fill="#475569" font-size="10.5" class="mono">system_overview · cpu · memory</text>
  <text x="334" y="553" fill="#475569" font-size="10.5" class="mono">storage · gpu · battery · network</text>
  <text x="334" y="571" fill="#475569" font-size="10.5" class="mono">board · pci_usb · sensors</text>
  <text x="334" y="591" fill="#475569" font-size="10.5">• Parse-time serial/MAC stripping</text>
  <text x="334" y="611" fill="#059669" font-size="10" class="mono">upgrade_analysis() in Python</text>

  <rect x="624" y="492" width="256" height="144" rx="8" fill="#FFFFFF" stroke="#0284C7" stroke-width="1.4" filter="url(#card-shadow)"/>
  <text x="640" y="515" fill="#0F172A" font-size="12.5" font-weight="700">RealRunner (Live Linux Host)</text>
  <text x="640" y="535" fill="#475569" font-size="10.5">• lscpu, lsblk, lspci, lsusb, ip</text>
  <text x="640" y="553" fill="#475569" font-size="10.5">• nvidia-smi, /proc, /sys, hwmon</text>
  <text x="640" y="571" fill="#475569" font-size="10.5">• 1 exact sudo -n dmidecode rule</text>
  <text x="640" y="589" fill="#475569" font-size="10.5">• Or --dmidecode-file snapshot</text>
  <text x="640" y="611" fill="#0284C7" font-size="10" class="mono">LC_ALL=C · 5s timeout · 256KB cap</text>

  <rect x="900" y="492" width="252" height="144" rx="8" fill="#FFFFFF" stroke="#7C3AED" stroke-width="1.4" filter="url(#card-shadow)"/>
  <text x="916" y="515" fill="#0F172A" font-size="12.5" font-weight="700">FixtureRunner (11 Scenarios)</text>
  <text x="916" y="535" fill="#475569" font-size="10.5">• laptop_2slots_1populated</text>
  <text x="916" y="553" fill="#475569" font-size="10.5">• nvidia_hybrid_gpu · desktop_4</text>
  <text x="916" y="571" fill="#475569" font-size="10.5">• permission_denied · vm_no_dmi</text>
  <text x="916" y="589" fill="#475569" font-size="10.5">• arm_sbc · malicious_device_name</text>
  <text x="916" y="611" fill="#6D28D9" font-size="10" class="mono">148 offline tests (~1s, 0 root)</text>

  <!-- Arrows Layer 2 -> Layer 3 -->
  <line x1="320" y1="424" x2="320" y2="454" stroke="#DC2626" stroke-width="2" marker-end="url(#arrow-rose)"/>
  <line x1="510" y1="454" x2="510" y2="424" stroke="#059669" stroke-width="2" marker-end="url(#arrow-emerald)"/>
  <line x1="604" y1="564" x2="624" y2="564" stroke="#475569" stroke-width="1.8" marker-end="url(#arrow-slate)"/>
  <line x1="880" y1="564" x2="900" y2="564" stroke="#7C3AED" stroke-width="1.8" stroke-dasharray="4,3"/>
"""
    return w, h, wrap_svg(w, h, body)


# ---------------------------------------------------------------------------
# 02: FRONTEND / BACKEND / MODEL INTERACTION DIAGRAM
# ---------------------------------------------------------------------------
def svg_02_frontend_backend_model() -> tuple[int, int, str]:
    w, h = 1200, 620
    # Four vertical swimlanes
    lanes = [
        (40, 240, "Browser · React 19 UI", "127.0.0.1:5173 (Vite Proxy)", "#7C3AED", "#F5F3FF"),
        (320, 260, "FastAPI Backend", "127.0.0.1:8765 · Security MW", "#0891B2", "#ECFEFF"),
        (620, 250, "Orchestrator & Tools", "Loop · Cache · Verifier", "#059669", "#ECFDF5"),
        (910, 250, "Local Ollama Runtime", "127.0.0.1:11434 · qwen3:4b", "#2563EB", "#EFF6FF"),
    ]
    lane_svg = []
    for x, lw, title, sub, col, fill in lanes:
        cx = x + lw // 2
        lane_svg.append(f"""
  <rect x="{x}" y="96" width="{lw}" height="58" rx="8" fill="{fill}" stroke="{col}" stroke-width="1.6"/>
  <text x="{cx}" y="120" text-anchor="middle" fill="#0F172A" font-size="13" font-weight="700">{title}</text>
  <text x="{cx}" y="140" text-anchor="middle" fill="{col}" font-size="10.5" class="mono">{sub}</text>
  <line x1="{cx}" y1="154" x2="{cx}" y2="594" stroke="{col}" stroke-width="1.4" stroke-dasharray="5,5" opacity="0.45"/>
""")

    steps = [
        (185, 160, 450, "#7C3AED", "arrow-violet", "1. POST /api/chat {question, scenario, session_id}", "Vite proxy -> 127.0.0.1:8765 (same-origin)"),
        (235, 450, 745, "#0891B2", "arrow-cyan", "2. Validate Host & Origin/Referer -> Orchestrator.ask()", "Rejects non-loopback Host/Origin with HTTP 403"),
        (285, 745, 1035, "#2563EB", "arrow-blue", "3. POST /api/chat (system_v1 + history + 10 tool schemas)", "temp=0.0, num_ctx=4096, budget <= 3,072 tok"),
        (335, 1035, 745, "#2563EB", "arrow-blue", "4. Structured tool_calls (e.g. get_memory, get_gpu)", "Checked for duplicates & multi-part omissions"),
        (385, 745, 745, "#059669", "arrow-emerald", "5. Validate enum args -> Execute via CommandRunner -> Parse + Fence", "Self-step: ToolEnvelope (PII stripped at parse time)"),
        (435, 745, 1035, "#2563EB", "arrow-blue", "6. Send &lt;&lt;&lt;UNTRUSTED_HARDWARE_DATA&gt;&gt;&gt; JSON envelopes", "Synthesize grounded plain-language answer"),
        (485, 1035, 745, "#2563EB", "arrow-blue", "7. Draft reply (strip_thinking_text + length check)", "Verify numbers, DDR MT/s, dual-GPU; 1x regen or fallback"),
        (540, 745, 450, "#059669", "arrow-emerald", "8. Redact TurnResult (answer, tool_trace, flags, telemetry)", "Never leaks raw serials, MACs, or hostnames"),
        (578, 450, 160, "#0891B2", "arrow-cyan", "9. JSON response -> TanStack Query renders answer + pipeline SVG", "No cookies, no DB, no telemetry"),
    ]
    step_svg = []
    for y, x1, x2, col, mk, label, sub in steps:
        if x1 == x2:
            # Self-call box
            step_svg.append(f"""
  <rect x="{x1 - 210}" y="{y - 16}" width="420" height="40" rx="6" fill="#ECFDF5" stroke="{col}" stroke-width="1.4"/>
  <text x="{x1}" y="{y}" text-anchor="middle" fill="#065F46" font-size="10.5" font-weight="700">{label}</text>
  <text x="{x1}" y="{y + 15}" text-anchor="middle" fill="#047857" font-size="9.5">{sub}</text>
""")
        else:
            mid = (x1 + x2) // 2
            step_svg.append(f"""
  <line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" stroke="{col}" stroke-width="2" marker-end="url(#{mk})"/>
  <rect x="{mid - 200}" y="{y - 24}" width="400" height="20" rx="4" fill="#FFFFFF" opacity="0.92"/>
  <text x="{mid}" y="{y - 10}" text-anchor="middle" fill="#0F172A" font-size="10.8" font-weight="700">{label}</text>
  <text x="{mid}" y="{y + 14}" text-anchor="middle" fill="#64748B" font-size="9.5">{sub}</text>
""")

    body = f"""
  <rect x="0" y="0" width="{w}" height="{h}" fill="#F8FAFC"/>
  {header_banner(w, "2. Frontend, FastAPI Backend & Local Model Interaction Sequence", "End-to-end loopback request flow from React Inspector UI through FastAPI middleware to local Ollama", "LOOPBACK · 127.0.0.1")}
  {"".join(lane_svg)}
  {"".join(step_svg)}
"""
    return w, h, wrap_svg(w, h, body)


# ---------------------------------------------------------------------------
# 03: HARDWARE DISCOVERY & PARSING PIPELINE
# ---------------------------------------------------------------------------
def svg_03_hardware_discovery() -> tuple[int, int, str]:
    w, h = 1200, 620
    body = f"""
  <rect x="0" y="0" width="{w}" height="{h}" fill="#F8FAFC"/>
  {header_banner(w, "3. Hardware Discovery, Fallback Chains & Parsing Pipeline", "Dual RealRunner / FixtureRunner execution, parse-time PII dropping, and deterministic Python derived math", "10 TOOLS · 11 FIXTURES")}

  <!-- Column 1: Sources & Fallback Chains -->
  <rect x="28" y="96" width="334" height="496" rx="10" fill="#EFF6FF" stroke="#93C5FD" stroke-width="1.4"/>
  <text x="44" y="121" fill="#1E3A8A" font-size="13" font-weight="700">1. ALLOW-LISTED LINUX SOURCES</text>

  <rect x="44" y="136" width="302" height="58" rx="6" fill="#FFFFFF" stroke="#2563EB" stroke-width="1.2"/>
  <text x="56" y="156" fill="#0F172A" font-size="11.5" font-weight="700">CPU · Fallback Chain</text>
  <text x="56" y="174" fill="#475569" font-size="10.2" class="mono">lscpu -J -&gt; /proc/cpuinfo + uname</text>

  <rect x="44" y="204" width="302" height="68" rx="6" fill="#FFFFFF" stroke="#D97706" stroke-width="1.2"/>
  <text x="56" y="224" fill="#0F172A" font-size="11.5" font-weight="700">Memory · Root-Safe Fallback</text>
  <text x="56" y="242" fill="#475569" font-size="10.2" class="mono">/proc/meminfo + dmidecode -t memory</text>
  <text x="56" y="259" fill="#B45309" font-size="9.8">sudo -n exact rule OR --dmidecode-file snapshot</text>

  <rect x="44" y="282" width="302" height="58" rx="6" fill="#FFFFFF" stroke="#0891B2" stroke-width="1.2"/>
  <text x="56" y="302" fill="#0F172A" font-size="11.5" font-weight="700">Storage · Non-Identifying Columns</text>
  <text x="56" y="320" fill="#475569" font-size="10.2" class="mono">lsblk -J -b (no SERIAL/WWN) + /sys/block</text>

  <rect x="44" y="350" width="302" height="58" rx="6" fill="#FFFFFF" stroke="#7C3AED" stroke-width="1.2"/>
  <text x="56" y="370" fill="#0F172A" font-size="11.5" font-weight="700">GPU · Multi-Adapter Detection</text>
  <text x="56" y="388" fill="#475569" font-size="10.2" class="mono">lspci -mm -nn + nvidia-smi -&gt; /sys/class/drm</text>

  <rect x="44" y="418" width="302" height="58" rx="6" fill="#FFFFFF" stroke="#059669" stroke-width="1.2"/>
  <text x="56" y="438" fill="#0F172A" font-size="11.5" font-weight="700">Network · Battery · Sensors · DMI</text>
  <text x="56" y="456" fill="#475569" font-size="9.8" class="mono">ip -j link -&gt; /sys/class/net · BAT · hwmon</text>

  <rect x="44" y="488" width="302" height="86" rx="6" fill="#F5F3FF" stroke="#7C3AED" stroke-width="1.3" stroke-dasharray="4,3"/>
  <text x="56" y="510" fill="#4C1D95" font-size="11.5" font-weight="700">Dual Runner Portability</text>
  <text x="56" y="528" fill="#475569" font-size="10.2">• RealRunner: subprocess(shell=False), LC_ALL=C</text>
  <text x="56" y="545" fill="#475569" font-size="10.2">• FixtureRunner: 11 sanitized JSON/text scenarios</text>
  <text x="56" y="562" fill="#6D28D9" font-size="10" class="mono">Same parsers + validators on both runners</text>

  <!-- Arrow 1 -> 2 -->
  <line x1="362" y1="330" x2="404" y2="330" stroke="#2563EB" stroke-width="2.5" marker-end="url(#arrow-blue)"/>

  <!-- Column 2: Pure Parsers & Privacy Hygiene -->
  <rect x="408" y="96" width="340" height="496" rx="10" fill="#F0FDFA" stroke="#5EEAD4" stroke-width="1.4"/>
  <text x="424" y="121" fill="#115E59" font-size="13" font-weight="700">2. PURE PARSERS &amp; PRIVACY FILTER</text>

  <rect x="424" y="140" width="308" height="120" rx="8" fill="#FFFFFF" stroke="#0D9488" stroke-width="1.3" filter="url(#card-shadow)"/>
  <text x="438" y="164" fill="#0F172A" font-size="12" font-weight="700">Locale &amp; Fault-Tolerant Normalization</text>
  <text x="438" y="184" fill="#475569" font-size="10.5">• German/non-English lscpu headers</text>
  <text x="438" y="202" fill="#475569" font-size="10.5">• European comma decimals (4900,0000)</text>
  <text x="438" y="220" fill="#475569" font-size="10.5">• Malformed JSON/text -&gt; partial / error</text>
  <text x="438" y="238" fill="#0D9488" font-size="10" class="mono">Never crashes on missing tools / VMs / ARM</text>

  <rect x="424" y="278" width="308" height="136" rx="8" fill="#FEF2F2" stroke="#DC2626" stroke-width="1.4" filter="url(#card-shadow)"/>
  <text x="438" y="302" fill="#991B1B" font-size="12" font-weight="700">Parse-Time PII Dropping (Zero Storage)</text>
  <text x="438" y="324" fill="#7F1D1D" font-size="10.5">✗ dmidecode: Serial Number, Asset Tag, Part #</text>
  <text x="438" y="343" fill="#7F1D1D" font-size="10.5">✗ ip -j link: address, broadcast, permaddr MACs</text>
  <text x="438" y="362" fill="#7F1D1D" font-size="10.5">✗ lsblk: SERIAL &amp; WWN omitted in argv</text>
  <text x="438" y="381" fill="#7F1D1D" font-size="10.5">✗ DMI/Battery: product_serial, uuid, serial_number</text>
  <text x="438" y="401" fill="#B91C1C" font-size="10" class="mono">Dropped BEFORE entering ToolEnvelope</text>

  <rect x="424" y="432" width="308" height="142" rx="8" fill="#FFFFFF" stroke="#059669" stroke-width="1.4" filter="url(#card-shadow)"/>
  <text x="438" y="456" fill="#0F172A" font-size="12" font-weight="700">Deterministic Python Math (upgrade.py)</text>
  <text x="438" y="476" fill="#475569" font-size="10.5">• slots_total, slots_populated, slots_free</text>
  <text x="438" y="494" fill="#475569" font-size="10.5">• max_single_dimm_gb &amp; headroom_gb</text>
  <text x="438" y="512" fill="#475569" font-size="10.5">• Board max marked confidence: "low"</text>
  <text x="438" y="530" fill="#475569" font-size="10.5">• Battery health_percent = full / design</text>
  <text x="438" y="552" fill="#059669" font-size="9.4" class="mono">LLM cites precomputed values — never arithmetic</text>

  <!-- Arrow 2 -> 3 -->
  <line x1="748" y1="330" x2="790" y2="330" stroke="#059669" stroke-width="2.5" marker-end="url(#arrow-emerald)"/>

  <!-- Column 3: Normalized ToolEnvelope -->
  <rect x="794" y="96" width="378" height="496" rx="10" fill="#F8FAFC" stroke="#0F172A" stroke-width="1.5"/>
  <rect x="794" y="96" width="378" height="36" rx="10" fill="#0F1D3A"/>
  <rect x="794" y="120" width="378" height="12" fill="#0F1D3A"/>
  <text x="812" y="119" fill="#F8FAFC" font-size="12.5" font-weight="700" class="mono">3. TYPED ToolEnvelope (Pydantic v2)</text>

  <rect x="812" y="148" width="342" height="262" rx="8" fill="#0B1220" stroke="#1E3A5F" stroke-width="1.2"/>
  <text x="828" y="174" fill="#67E8F9" font-size="11" class="mono">{{</text>
  <text x="844" y="194" fill="#93C5FD" font-size="11" class="mono">"tool": <tspan fill="#A7F3D0">"get_memory"</tspan>,</text>
  <text x="844" y="214" fill="#93C5FD" font-size="11" class="mono">"status": <tspan fill="#A7F3D0">"ok" | "partial" | "unsupported"</tspan>,</text>
  <text x="844" y="234" fill="#93C5FD" font-size="11" class="mono">"data": <tspan fill="#FDE68A">{{ structured numeric fields }}</tspan>,</text>
  <text x="844" y="254" fill="#93C5FD" font-size="11" class="mono">"notes": <tspan fill="#CBD5E1">["SMBIOS board max is low-conf"]</tspan>,</text>
  <text x="844" y="274" fill="#93C5FD" font-size="11" class="mono">"sources": <tspan fill="#CBD5E1">["/proc/meminfo", "dmidecode"]</tspan>,</text>
  <text x="844" y="294" fill="#93C5FD" font-size="11" class="mono">"confidence": <tspan fill="#A7F3D0">"high" | "medium" | "low"</tspan>,</text>
  <text x="844" y="314" fill="#93C5FD" font-size="11" class="mono">"unknown_reasons": <tspan fill="#FCA5A5">[</tspan></text>
  <text x="862" y="334" fill="#FCA5A5" font-size="10.2" class="mono">"permission_denied" | "tool_missing"</text>
  <text x="862" y="352" fill="#FCA5A5" font-size="10.2" class="mono">"unsupported_hardware"</text>
  <text x="844" y="370" fill="#FCA5A5" font-size="11" class="mono">]</text>
  <text x="828" y="392" fill="#67E8F9" font-size="11" class="mono">}}</text>

  <rect x="812" y="426" width="342" height="148" rx="8" fill="#FFFFFF" stroke="#0891B2" stroke-width="1.3"/>
  <text x="828" y="450" fill="#0F172A" font-size="12" font-weight="700">Downstream Guarantees</text>
  <text x="828" y="472" fill="#475569" font-size="10.5">1. Cached in ToolResultCache (3600s / 15s TTL)</text>
  <text x="828" y="492" fill="#475569" font-size="10.5">2. Wrapped in &lt;&lt;&lt;UNTRUSTED_HARDWARE_DATA&gt;&gt;&gt;</text>
  <text x="828" y="512" fill="#475569" font-size="10.5">3. Verifier indexes ONLY numeric data fields</text>
  <text x="828" y="532" fill="#475569" font-size="10.5">4. Powers UI Topology SVG &amp; Raw-Facts Fallback</text>
  <text x="828" y="556" fill="#0891B2" font-size="10" class="mono">Single typed schema for CLI, Web UI &amp; Eval</text>
"""
    return w, h, wrap_svg(w, h, body)


# ---------------------------------------------------------------------------
# 04: LLM REQUEST & RESPONSE LIFECYCLE
# ---------------------------------------------------------------------------
def svg_04_llm_lifecycle() -> tuple[int, int, str]:
    w, h = 1200, 560
    body = f"""
  <rect x="0" y="0" width="{w}" height="{h}" fill="#F8FAFC"/>
  {header_banner(w, "4. Local LLM Request, Streaming & Thinking-Safe Response Lifecycle", "Direct httpx /api/chat adapter with loopback guard, /no_think optimization, and Ollama 0.30.5 truncation defense", "OLLAMA · QWEN3:4B")}

  <!-- Top Row: Request Prep -->
  <rect x="34" y="104" width="246" height="154" rx="10" fill="#FFFFFF" stroke="#2563EB" stroke-width="1.5" filter="url(#card-shadow)"/>
  <rect x="34" y="104" width="246" height="30" rx="10" fill="#EFF6FF"/>
  <text x="48" y="124" fill="#1E3A8A" font-size="12" font-weight="700">1. Prompt &amp; Budget Guard</text>
  <text x="48" y="150" fill="#334155" font-size="10.8">• system_v1.md (9 rules + /no_think)</text>
  <text x="48" y="170" fill="#334155" font-size="10.8">• Conversation history + 10 schemas</text>
  <text x="48" y="190" fill="#334155" font-size="10.8">• Char/3.2 estimate &lt;= 3,072 tok</text>
  <text x="48" y="210" fill="#334155" font-size="10.8">• 3-stage compaction if near cap</text>
  <text x="48" y="236" fill="#0284C7" font-size="10" class="mono">Eval peak: 1,919 / 4,096 (46.9%)</text>

  <line x1="280" y1="181" x2="322" y2="181" stroke="#2563EB" stroke-width="2.2" marker-end="url(#arrow-blue)"/>

  <rect x="326" y="104" width="254" height="154" rx="10" fill="#FFFFFF" stroke="#0891B2" stroke-width="1.5" filter="url(#card-shadow)"/>
  <rect x="326" y="104" width="254" height="30" rx="10" fill="#ECFEFF"/>
  <text x="340" y="124" fill="#155E75" font-size="12" font-weight="700">2. Loopback &amp; Readiness Gate</text>
  <text x="340" y="150" fill="#334155" font-size="10.8">• validate_ollama_host():</text>
  <text x="340" y="168" fill="#0E7490" font-size="10.2" class="mono">  127.0.0.0/8 | ::1 | localhost | unix</text>
  <text x="340" y="188" fill="#334155" font-size="10.8">• Rejects remote -&gt; LoopbackGuardError</text>
  <text x="340" y="208" fill="#334155" font-size="10.8">• GET /api/tags backoff (5x, 0.5s)</text>
  <text x="340" y="236" fill="#059669" font-size="10" class="mono">Zero cloud egress (socket tested)</text>

  <line x1="580" y1="181" x2="622" y2="181" stroke="#0891B2" stroke-width="2.2" marker-end="url(#arrow-cyan)"/>

  <rect x="626" y="104" width="260" height="154" rx="10" fill="#FFFFFF" stroke="#7C3AED" stroke-width="1.5" filter="url(#card-shadow)"/>
  <rect x="626" y="104" width="260" height="30" rx="10" fill="#F5F3FF"/>
  <text x="640" y="124" fill="#4C1D95" font-size="12" font-weight="700">3. POST /api/chat Payload</text>
  <text x="640" y="150" fill="#334155" font-size="10.5" class="mono">model: "qwen3:4b"</text>
  <text x="640" y="169" fill="#334155" font-size="10.5" class="mono">temperature: 0.0 (override 0.6)</text>
  <text x="640" y="188" fill="#334155" font-size="10.5" class="mono">num_ctx: 4096 · num_predict: 1024</text>
  <text x="640" y="207" fill="#334155" font-size="10.5" class="mono">repeat_penalty: 1.1 · think: false</text>
  <text x="640" y="236" fill="#6D28D9" font-size="10" class="mono">/no_think cut eval_count 421 -&gt; 187</text>

  <line x1="886" y1="181" x2="928" y2="181" stroke="#7C3AED" stroke-width="2.2" marker-end="url(#arrow-violet)"/>

  <rect x="932" y="104" width="234" height="154" rx="10" fill="#0F1D3A" stroke="#38BDF8" stroke-width="1.6"/>
  <text x="1049" y="132" text-anchor="middle" fill="#67E8F9" font-size="13" font-weight="700">Ollama 0.30.5 Engine</text>
  <text x="1049" y="156" text-anchor="middle" fill="#E2E8F0" font-size="11" class="mono">qwen3:4b (Q4_K_M)</text>
  <text x="1049" y="178" text-anchor="middle" fill="#94A3B8" font-size="10.5">3.5 GB VRAM/RAM footprint</text>
  <text x="1049" y="198" text-anchor="middle" fill="#A7F3D0" font-size="10.5" class="mono">82% GPU / 18% CPU</text>
  <text x="1049" y="222" text-anchor="middle" fill="#FDE68A" font-size="10" class="mono">NDJSON stream or JSON reply</text>
  <text x="1049" y="242" text-anchor="middle" fill="#94A3B8" font-size="9.5">Returns eval_count &amp; done_reason</text>

  <!-- Vertical connector down to Response Defense -->
  <path d="M 1049 258 L 1049 306 L 970 306" fill="none" stroke="#0891B2" stroke-width="2.2" marker-end="url(#arrow-cyan)"/>

  <!-- Bottom Row: Empirical Ollama Quirk & Stream Sanitization -->
  <rect x="34" y="302" width="1132" height="232" rx="10" fill="#FFFBEB" stroke="#F59E0B" stroke-width="1.5"/>
  <text x="52" y="328" fill="#92400E" font-size="13" font-weight="700">4. THINKING-SAFE STREAM PARSER &amp; OLLAMA 0.30.5 QUIRK MITIGATION (hwassistant/llm/base.py + ollama.py)</text>

  <rect x="52" y="344" width="338" height="172" rx="8" fill="#FFFFFF" stroke="#D97706" stroke-width="1.3"/>
  <text x="68" y="368" fill="#0F172A" font-size="12" font-weight="700">Observed Ollama 0.30.5 Behavior</text>
  <text x="68" y="390" fill="#475569" font-size="10.5">With think=False, Ollama stops separating</text>
  <text x="68" y="408" fill="#475569" font-size="10.5">reasoning into message.thinking and writes</text>
  <text x="68" y="426" fill="#475569" font-size="10.5">untagged monologue ending in &lt;/think&gt; into</text>
  <text x="68" y="444" fill="#475569" font-size="10.5">message.content. If num_predict=1024 hits</text>
  <text x="68" y="462" fill="#475569" font-size="10.5">mid-thought, &lt;/think&gt; never closes!</text>
  <text x="68" y="492" fill="#B45309" font-size="10" class="mono">done_reason == "length" without &lt;/think&gt;</text>

  <line x1="390" y1="430" x2="426" y2="430" stroke="#D97706" stroke-width="2" marker-end="url(#arrow-amber)"/>

  <rect x="430" y="344" width="346" height="172" rx="8" fill="#FFFFFF" stroke="#0891B2" stroke-width="1.3"/>
  <text x="446" y="368" fill="#0F172A" font-size="12" font-weight="700">Finite-State Stream &amp; Strip Filter</text>
  <text x="446" y="390" fill="#475569" font-size="10.5">1. Buffer tokens while inside &lt;think&gt;...&lt;/think&gt;</text>
  <text x="446" y="410" fill="#475569" font-size="10.5">2. If &lt;/think&gt; arrives without opening tag,</text>
  <text x="446" y="428" fill="#475569" font-size="10.5">   discard everything up to &lt;/think&gt;</text>
  <text x="446" y="448" fill="#475569" font-size="10.5">3. Stream clean final tokens live to CLI</text>
  <text x="446" y="468" fill="#475569" font-size="10.5">4. Also strip &lt;thought&gt;/&lt;reasoning&gt; tags</text>
  <text x="446" y="494" fill="#0891B2" font-size="10" class="mono">strip_thinking_text() · mandatory</text>

  <line x1="776" y1="430" x2="812" y2="430" stroke="#059669" stroke-width="2" marker-end="url(#arrow-emerald)"/>

  <rect x="816" y="344" width="332" height="172" rx="8" fill="#ECFDF5" stroke="#059669" stroke-width="1.4"/>
  <text x="832" y="368" fill="#065F46" font-size="12" font-weight="700">Guaranteed Output Outcomes</text>
  <text x="832" y="392" fill="#064E3B" font-size="10.8">• Normal reply -&gt; Grounding Verifier</text>
  <text x="832" y="414" fill="#064E3B" font-size="10.8">• Truncated thought -&gt; flag</text>
  <text x="832" y="432" fill="#047857" font-size="10.2" class="mono">  truncated_thinking=True</text>
  <text x="832" y="452" fill="#064E3B" font-size="10.8">  -&gt; 1x Regen -&gt; Raw-Facts Fallback</text>
  <text x="832" y="494" fill="#059669" font-size="11" font-weight="700" class="mono">Measured Thinking Leak Rate: 0.0%</text>
"""
    return w, h, wrap_svg(w, h, body)


# ---------------------------------------------------------------------------
# 05: TOOL ORCHESTRATION WORKFLOW
# ---------------------------------------------------------------------------
def svg_05_tool_orchestration() -> tuple[int, int, str]:
    w, h = 1200, 620
    body = f"""
  <rect x="0" y="0" width="{w}" height="{h}" fill="#F8FAFC"/>
  {header_banner(w, "5. Bounded Tool Orchestration & Multi-Part Recovery Workflow", "hwassistant/orchestrator/loop.py — Pre-LLM policy gates, 4-iter cap, dedup, partial-tool recovery, and TTL cache", "MAX 4 ITERATIONS")}

  <!-- Node 1: User Query -->
  <rect x="36" y="112" width="176" height="74" rx="10" fill="#0F1D3A" stroke="#38BDF8" stroke-width="1.5"/>
  <text x="124" y="143" text-anchor="middle" fill="#F8FAFC" font-size="12.5" font-weight="700">User Question</text>
  <text x="124" y="164" text-anchor="middle" fill="#67E8F9" font-size="10" class="mono">CLI or POST /chat</text>

  <line x1="212" y1="149" x2="254" y2="149" stroke="#475569" stroke-width="2" marker-end="url(#arrow-slate)"/>

  <!-- Node 2: Pre-LLM Policy Gate -->
  <rect x="258" y="102" width="236" height="94" rx="10" fill="#FEF2F2" stroke="#DC2626" stroke-width="1.5"/>
  <text x="376" y="126" text-anchor="middle" fill="#991B1B" font-size="12.5" font-weight="700">Pre-LLM Policy Gate</text>
  <text x="376" y="146" text-anchor="middle" fill="#7F1D1D" font-size="10.5">is_write_request()?</text>
  <text x="376" y="164" text-anchor="middle" fill="#7F1D1D" font-size="10.5">is_clearly_out_of_scope()?</text>
  <text x="376" y="184" text-anchor="middle" fill="#DC2626" font-size="10" class="mono">Deterministic · 0 ms latency</text>

  <!-- Branch Down: Immediate Refusal -->
  <line x1="376" y1="196" x2="376" y2="252" stroke="#DC2626" stroke-width="2" marker-end="url(#arrow-rose)"/>
  <text x="386" y="230" fill="#DC2626" font-size="10" font-weight="700">YES</text>
  <rect x="258" y="256" width="236" height="66" rx="8" fill="#FFFFFF" stroke="#DC2626" stroke-width="1.3"/>
  <text x="376" y="280" text-anchor="middle" fill="#991B1B" font-size="11.5" font-weight="700">Immediate Refusal</text>
  <text x="376" y="300" text-anchor="middle" fill="#475569" font-size="10" class="mono">read_only_refusal / out_of_scope</text>
  <text x="376" y="314" text-anchor="middle" fill="#64748B" font-size="9.5">Zero LLM or tool calls executed</text>

  <!-- Branch Right: Bounded Loop -->
  <line x1="494" y1="149" x2="546" y2="149" stroke="#059669" stroke-width="2" marker-end="url(#arrow-emerald)"/>
  <text x="510" y="140" fill="#059669" font-size="10" font-weight="700">NO</text>

  <!-- Bounded Loop Container -->
  <rect x="550" y="96" width="620" height="332" rx="12" fill="#EFF6FF" stroke="#2563EB" stroke-width="1.6"/>
  <text x="568" y="120" fill="#1E3A8A" font-size="13" font-weight="700">BOUNDED ORCHESTRATOR LOOP (max_iterations = 4)</text>

  <rect x="570" y="136" width="268" height="92" rx="8" fill="#FFFFFF" stroke="#2563EB" stroke-width="1.3" filter="url(#card-shadow)"/>
  <text x="584" y="158" fill="#0F172A" font-size="12" font-weight="700">Step A: Context Budget &amp; LLM Call</text>
  <text x="584" y="177" fill="#475569" font-size="10.3">• ensure_context_budget(&lt;=3,072 tok)</text>
  <text x="584" y="194" fill="#475569" font-size="10.3">• Send history + 10 tool schemas</text>
  <text x="584" y="211" fill="#2563EB" font-size="10" class="mono">• Returns tool_calls[] OR draft text</text>

  <line x1="838" y1="182" x2="880" y2="182" stroke="#2563EB" stroke-width="2" marker-end="url(#arrow-blue)"/>

  <rect x="884" y="136" width="266" height="92" rx="8" fill="#FFFFFF" stroke="#0891B2" stroke-width="1.3" filter="url(#card-shadow)"/>
  <text x="898" y="158" fill="#0F172A" font-size="12" font-weight="700">Step B: Validate, Dedup &amp; Cache</text>
  <text x="898" y="177" fill="#475569" font-size="10.3">• ToolCallValidator (enum args only)</text>
  <text x="898" y="194" fill="#475569" font-size="10.3">• Deduplicate repeated calls/turn</text>
  <text x="898" y="211" fill="#0891B2" font-size="10" class="mono">• Cache: static 3600s / dynamic 15s</text>

  <line x1="1017" y1="228" x2="1017" y2="262" stroke="#0891B2" stroke-width="2" marker-end="url(#arrow-cyan)"/>

  <rect x="884" y="266" width="266" height="140" rx="8" fill="#FFFFFF" stroke="#059669" stroke-width="1.3" filter="url(#card-shadow)"/>
  <text x="898" y="288" fill="#0F172A" font-size="12" font-weight="700">Step C: Execute &amp; Fence Envelope</text>
  <text x="898" y="308" fill="#475569" font-size="10.3">• Run allow-listed tool (shell=False)</text>
  <text x="898" y="326" fill="#475569" font-size="10.3">• Log invalid calls -&gt; BlockedAttemptLog</text>
  <text x="898" y="344" fill="#475569" font-size="10.3">• Strip ANSI &amp; wrap in</text>
  <text x="898" y="362" fill="#059669" font-size="9.8" class="mono">  &lt;&lt;&lt;UNTRUSTED_HARDWARE_DATA&gt;&gt;&gt;</text>
  <text x="898" y="384" fill="#475569" font-size="10.3">• Append tool message -&gt; loop back</text>

  <!-- Loopback arrow Step C -> Step A -->
  <path d="M 884 336 L 856 336 L 856 246 L 704 246 L 704 228" fill="none" stroke="#2563EB" stroke-width="1.8" stroke-dasharray="4,3" marker-end="url(#arrow-blue)"/>

  <!-- Step D: Skipped-Tool & Multi-Part Recovery -->
  <rect x="570" y="266" width="268" height="140" rx="8" fill="#FFFBEB" stroke="#D97706" stroke-width="1.4" filter="url(#card-shadow)"/>
  <text x="584" y="288" fill="#92400E" font-size="12" font-weight="700">Step D: Skipped / Partial Recovery</text>
  <text x="584" y="308" fill="#78350F" font-size="10.3">• decompose_multipart_tools(question)</text>
  <text x="584" y="326" fill="#78350F" font-size="10.3">• Compound overrides ("CPU temp")</text>
  <text x="584" y="344" fill="#78350F" font-size="10.3">• If hardware tool skipped OR omitted:</text>
  <text x="584" y="362" fill="#B45309" font-size="10.2">  1) 1x corrective retry naming missing</text>
  <text x="584" y="380" fill="#B45309" font-size="10.2">  2) Safety-net router executes missing</text>
  <text x="584" y="396" fill="#92400E" font-size="9.6" class="mono">flags: skipped_tool_retry / fallback_router</text>

  <!-- Bottom: Output Handoff -->
  <rect x="36" y="460" width="1134" height="126" rx="10" fill="#ECFDF5" stroke="#059669" stroke-width="1.5"/>
  <text x="56" y="486" fill="#065F46" font-size="13" font-weight="700">FINAL STAGE · GROUNDING VERIFICATION &amp; TRACEABLE TurnResult</text>

  <rect x="56" y="500" width="338" height="68" rx="8" fill="#FFFFFF" stroke="#059669" stroke-width="1.3"/>
  <text x="72" y="523" fill="#0F172A" font-size="11.8" font-weight="700">1. Draft -&gt; Grounding Verifier</text>
  <text x="72" y="542" fill="#475569" font-size="10.3">Checks numeric claims, DDR MT/s vs MHz,</text>
  <text x="72" y="558" fill="#475569" font-size="10.3">NVMe/battery/slot/dual-GPU, thinking leaks</text>

  <line x1="394" y1="534" x2="430" y2="534" stroke="#059669" stroke-width="2" marker-end="url(#arrow-emerald)"/>

  <rect x="434" y="500" width="338" height="68" rx="8" fill="#FFFFFF" stroke="#D97706" stroke-width="1.3"/>
  <text x="450" y="523" fill="#0F172A" font-size="11.8" font-weight="700">2. Mismatch / Truncated Thinking?</text>
  <text x="450" y="542" fill="#475569" font-size="10.3">1x strict regeneration with raw facts + /no_think</text>
  <text x="450" y="558" fill="#B45309" font-size="10.3">Else -&gt; deterministic raw-facts fallback</text>

  <line x1="772" y1="534" x2="808" y2="534" stroke="#059669" stroke-width="2" marker-end="url(#arrow-emerald)"/>

  <rect x="812" y="500" width="338" height="68" rx="8" fill="#FFFFFF" stroke="#2563EB" stroke-width="1.3"/>
  <text x="828" y="523" fill="#0F172A" font-size="11.8" font-weight="700">3. Return Typed TurnResult</text>
  <text x="828" y="542" fill="#475569" font-size="10.2" class="mono">answer · tool_trace · verification</text>
  <text x="828" y="558" fill="#2563EB" font-size="10.2" class="mono">TurnFlags · unknown_reasons · telemetry</text>

  <line x1="704" y1="428" x2="704" y2="460" stroke="#059669" stroke-width="2.2" marker-end="url(#arrow-emerald)"/>
"""
    return w, h, wrap_svg(w, h, body)


# ---------------------------------------------------------------------------
# 06: GROUNDING & VERIFICATION WORKFLOW
# ---------------------------------------------------------------------------
def svg_06_grounding_verification() -> tuple[int, int, str]:
    w, h = 1200, 620
    body = f"""
  <rect x="0" y="0" width="{w}" height="{h}" fill="#F8FAFC"/>
  {header_banner(w, "6. Structured-Numeric Grounding & Verification Pipeline", "hwassistant/orchestrator/verifier.py — Eliminating silent numeric hallucinations and untrusted-string spoofing", "0.0% HALLUCINATIONS")}

  <!-- Left Inputs -->
  <rect x="34" y="106" width="286" height="164" rx="10" fill="#EFF6FF" stroke="#2563EB" stroke-width="1.5"/>
  <text x="50" y="131" fill="#1E3A8A" font-size="12.5" font-weight="700">Input A: Turn ToolEnvelopes</text>
  <text x="50" y="153" fill="#334155" font-size="10.6">DFS _walk() over structured numeric fields</text>
  <text x="50" y="173" fill="#DC2626" font-size="10.5" font-weight="700">SKIPS UNTRUSTED_TEXT_KEYS:</text>
  <text x="50" y="192" fill="#64748B" font-size="9.8" class="mono">model, device, vendor, product_name,</text>
  <text x="50" y="208" fill="#64748B" font-size="9.8" class="mono">raw, notes, description, name</text>
  <text x="50" y="232" fill="#059669" font-size="10.3">Prevents injected "999 GB" in USB strings</text>
  <text x="50" y="250" fill="#059669" font-size="10.3">from entering the grounded number index!</text>

  <rect x="34" y="294" width="286" height="140" rx="10" fill="#F5F3FF" stroke="#7C3AED" stroke-width="1.5"/>
  <text x="50" y="319" fill="#4C1D95" font-size="12.5" font-weight="700">Input B: Model Draft Answer</text>
  <text x="50" y="342" fill="#334155" font-size="10.6">1. Check truncated_thinking flag</text>
  <text x="50" y="362" fill="#334155" font-size="10.6">2. Check residual &lt;think&gt; / &lt;/think&gt; leaks</text>
  <text x="50" y="382" fill="#334155" font-size="10.6">3. Regex extract numeric + unit claims</text>
  <text x="50" y="402" fill="#334155" font-size="10.6">4. Extract count &amp; categorical claims</text>
  <text x="50" y="422" fill="#6D28D9" font-size="10" class="mono">(GB, GiB, MT/s, MHz, GHz, °C, RPM, slots)</text>

  <!-- Arrows into Center Verifier -->
  <line x1="320" y1="188" x2="366" y2="256" stroke="#2563EB" stroke-width="2" marker-end="url(#arrow-blue)"/>
  <line x1="320" y1="364" x2="366" y2="306" stroke="#7C3AED" stroke-width="2" marker-end="url(#arrow-violet)"/>

  <!-- Center Verifier Matrix -->
  <rect x="370" y="106" width="446" height="328" rx="10" fill="#FFFFFF" stroke="#0891B2" stroke-width="1.8" filter="url(#card-shadow)"/>
  <rect x="370" y="106" width="446" height="36" rx="10" fill="#0F1D3A"/>
  <rect x="370" y="130" width="446" height="12" fill="#0F1D3A"/>
  <text x="388" y="129" fill="#67E8F9" font-size="12.5" font-weight="700" class="mono">UNIT-FAMILY &amp; CATEGORICAL VERIFIER</text>

  <!-- Unit Families Grid -->
  <rect x="388" y="156" width="200" height="82" rx="6" fill="#ECFEFF" stroke="#0891B2" stroke-width="1.1"/>
  <text x="398" y="175" fill="#155E75" font-size="11" font-weight="700">Capacity &amp; Frequency</text>
  <text x="398" y="193" fill="#334155" font-size="10" class="mono">size_mb: MiB/GiB/GB/TB</text>
  <text x="398" y="209" fill="#334155" font-size="10" class="mono">freq_mhz: CPU MHz/GHz</text>
  <text x="398" y="225" fill="#334155" font-size="10" class="mono">net_mbps · temp_c · rpm</text>

  <rect x="602" y="156" width="198" height="82" rx="6" fill="#FFFBEB" stroke="#D97706" stroke-width="1.2"/>
  <text x="612" y="175" fill="#92400E" font-size="11" font-weight="700">Strict DDR Separation</text>
  <text x="612" y="193" fill="#78350F" font-size="10" class="mono">mts: 3200 MT/s</text>
  <text x="612" y="209" fill="#78350F" font-size="10" class="mono">ddr_clock_mhz: 1600 MHz</text>
  <text x="612" y="225" fill="#B45309" font-size="9.5">Never equates MT/s == MHz!</text>

  <rect x="388" y="250" width="412" height="168" rx="6" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.1"/>
  <text x="400" y="271" fill="#0F172A" font-size="11.5" font-weight="700">Categorical &amp; Safety Assertions</text>
  <text x="400" y="292" fill="#334155" font-size="10.4">✓ NVMe claim only allowed when NVMe disk present in storage</text>
  <text x="400" y="311" fill="#334155" font-size="10.4">✓ Battery percentage forbidden when battery status=unsupported</text>
  <text x="400" y="330" fill="#334155" font-size="10.4">✓ Physical slot count forbidden on dmidecode permission_denied</text>
  <text x="400" y="349" fill="#334155" font-size="10.4">✓ Hybrid GPU answers must name ALL detected GPU vendors</text>
  <text x="400" y="368" fill="#334155" font-size="10.4">✓ Numeric tolerance handles binary GiB vs decimal GB safely</text>
  <text x="400" y="388" fill="#059669" font-size="10.2" class="mono">Rejects invented VRAM, speeds, cores, or slot counts</text>

  <!-- Right Decision Outcomes -->
  <line x1="816" y1="205" x2="864" y2="165" stroke="#059669" stroke-width="2.2" marker-end="url(#arrow-emerald)"/>
  <rect x="868" y="106" width="298" height="118" rx="10" fill="#ECFDF5" stroke="#059669" stroke-width="1.6"/>
  <text x="884" y="132" fill="#065F46" font-size="13" font-weight="700">PASS -&gt; Grounded Answer</text>
  <text x="884" y="155" fill="#064E3B" font-size="10.8">• verification.ok = True</text>
  <text x="884" y="175" fill="#064E3B" font-size="10.8">• Streamed / displayed with</text>
  <text x="884" y="193" fill="#047857" font-size="10.5" class="mono">  Verified badge + tool_trace</text>
  <text x="884" y="212" fill="#059669" font-size="10" class="mono">88.2% strict model pass (quick eval)</text>

  <line x1="816" y1="315" x2="864" y2="335" stroke="#D97706" stroke-width="2.2" marker-end="url(#arrow-amber)"/>
  <rect x="868" y="248" width="298" height="186" rx="10" fill="#FFFBEB" stroke="#D97706" stroke-width="1.6"/>
  <text x="884" y="274" fill="#92400E" font-size="13" font-weight="700">MISMATCH / TRUNCATED</text>
  <text x="884" y="298" fill="#78350F" font-size="10.8">1. Trigger 1x strict regeneration</text>
  <text x="884" y="317" fill="#78350F" font-size="10.5">   Inject exact precomputed facts</text>
  <text x="884" y="335" fill="#78350F" font-size="10.5">   + mismatch reason + /no_think</text>
  <text x="884" y="358" fill="#78350F" font-size="10.8">2. Re-run Grounding Verifier</text>
  <text x="884" y="381" fill="#B45309" font-size="10.5" font-weight="700">3. If still invalid or timeout:</text>
  <text x="884" y="401" fill="#92400E" font-size="10.2" class="mono">   render_raw_facts_fallback()</text>
  <text x="884" y="420" fill="#DC2626" font-size="9.8" class="mono">   answered_from_raw_facts=True</text>

  <!-- Bottom Integrity Bar -->
  <rect x="34" y="464" width="1132" height="122" rx="10" fill="#0F1D3A" stroke="#22D3EE" stroke-width="1.5"/>
  <text x="56" y="492" fill="#67E8F9" font-size="13" font-weight="700">HONEST REPORTING CONTRACT (CLI, WEB UI &amp; EVALUATION HARNESS)</text>
  <text x="56" y="518" fill="#E2E8F0" font-size="11.2">• Raw-facts fallback covers EVERY gathered tool in multi-tool queries and is always disclosed to the user via TurnFlags.</text>
  <text x="56" y="540" fill="#E2E8F0" font-size="11.2">• In scripts/eval.py, raw-facts fallback is recorded as outcome="raw_facts_fallback" (11.8%), NEVER counted as a strict model "pass".</text>
  <text x="56" y="562" fill="#A7F3D0" font-size="11.2" class="mono">• Result: 0.0% final hallucinated numbers · 0.0% thinking leaks · 100.0% end-to-end grounded accuracy (in-sample quick eval).</text>
"""
    return w, h, wrap_svg(w, h, body)


# ---------------------------------------------------------------------------
# 07: SAFETY & PROMPT-INJECTION DEFENSE LAYERS
# ---------------------------------------------------------------------------
def svg_07_safety_layers() -> tuple[int, int, str]:
    w, h = 1200, 620
    layers = [
        (1, "Layer 1 · Network &amp; Browser Perimeter", "Loopback-only binding (127.0.0.1:8765), LoopbackSecurityMiddleware (Host/Origin/Referer -&gt; 403),", "no wildcard CORS, no cookies, no OpenAPI docs, and no sudo execution over HTTP.", "tests/test_web_api.py", "#2563EB", "#EFF6FF"),
        (2, "Layer 2 · Pre-LLM Deterministic Policy Gate", "is_write_request() &amp; is_clearly_out_of_scope() deterministically refuse overclocking,", "BIOS flashing, disk formatting, and driver installs at 0 ms before touching LLM or tools.", "tests/test_orchestrator.py", "#7C3AED", "#F5F3FF"),
        (3, "Layer 3 · Typed Tool &amp; Static Command Allow-List", "Immutable MappingProxyType of 10 static argv tuples (shell=False), enum-only ToolCallValidator,", "sanitized env (LC_ALL=C), 5s timeout, 256 KB cap, and bounded BlockedAttemptLog.", "tests/test_safety.py (212-case fuzz)", "#DC2626", "#FEF2F2"),
        (4, "Layer 4 · Path, Symlink &amp; Privilege Containment", "Explicit ALLOWED_FILE_PATTERNS regex, forbidden token blocklist, os.path.realpath guard,", "and one exact sudo -n /usr/sbin/dmidecode -t memory rule (never runs as root).", "tests/test_safety.py (symlink/root)", "#EA580C", "#FFF7ED"),
        (5, "Layer 5 · Untrusted Hardware Data Fencing", "ANSI/control-char stripping, field length caps, &lt;&lt;&lt; / &gt;&gt;&gt; delimiter neutralization,", "wrapping tool JSON inside &lt;&lt;&lt;UNTRUSTED_HARDWARE_DATA&gt;&gt;&gt; + explicit system_v1.md rule.", "tests/fixtures/malicious_device_name/", "#D97706", "#FFFBEB"),
        (6, "Layer 6 · Structured-Only Numeric Verification", "Even if a hardware injection fools the 4B model, verifier.py indexes ONLY structured numeric", "fields (skipping untrusted device names) and blocks fabricated RAM/GPU/slot specs.", "eval injection_usb_device (0.0%)", "#059669", "#ECFDF5"),
    ]
    rows = []
    y = 100
    for num, title, desc1, desc2, test_ref, col, bg in layers:
        rows.append(f"""
  <rect x="34" y="{y}" width="1132" height="78" rx="9" fill="{bg}" stroke="{col}" stroke-width="1.5"/>
  <rect x="34" y="{y}" width="10" height="78" rx="4" fill="{col}"/>
  <circle cx="72" cy="{y + 39}" r="18" fill="{col}"/>
  <text x="72" y="{y + 44}" text-anchor="middle" fill="#FFFFFF" font-size="14" font-weight="700">{num}</text>
  <text x="106" y="{y + 24}" fill="#0F172A" font-size="13" font-weight="700">{title}</text>
  <text x="106" y="{y + 44}" fill="#334155" font-size="10.6">{desc1}</text>
  <text x="106" y="{y + 62}" fill="#334155" font-size="10.6">{desc2}</text>
  <rect x="846" y="{y + 21}" width="304" height="36" rx="6" fill="#FFFFFF" stroke="{col}" stroke-width="1"/>
  <text x="998" y="{y + 43}" text-anchor="middle" fill="{col}" font-size="9.8" font-weight="600" class="mono">{test_ref}</text>
""")
        y += 85

    body = f"""
  <rect x="0" y="0" width="{w}" height="{h}" fill="#F8FAFC"/>
  {header_banner(w, "7. Six-Layer Safety & Prompt-Injection Defense-in-Depth Stack", "Every untrusted boundary — browser tabs, LLM outputs, hardware strings, and filesystem paths — is independently gated", "DEFENSE IN DEPTH")}
  {"".join(rows)}
"""
    return w, h, wrap_svg(w, h, body)


# ---------------------------------------------------------------------------
# 08: DATA FLOW & PRIVACY BOUNDARIES
# ---------------------------------------------------------------------------
def svg_08_data_flow_privacy() -> tuple[int, int, str]:
    w, h = 1200, 620
    body = f"""
  <rect x="0" y="0" width="{w}" height="{h}" fill="#F8FAFC"/>
  {header_banner(w, "8. Data Flow, Trust Zones & Privacy Boundaries", "Zero-egress loopback architecture: where raw hardware identifiers are stripped, redacted, or blocked", "0 LEAK HITS · LOCAL")}

  <!-- Zone 1: Local Host Machine Boundary -->
  <rect x="28" y="96" width="848" height="496" rx="12" fill="#F0FDF4" stroke="#059669" stroke-width="2"/>
  <text x="48" y="122" fill="#065F46" font-size="13.5" font-weight="700">TRUST ZONE: LOCAL LINUX MACHINE (LOOPBACK ONLY · 127.0.0.1 / ::1)</text>

  <!-- Sub-box 1: Raw OS -->
  <rect x="48" y="142" width="236" height="214" rx="9" fill="#FEF2F2" stroke="#DC2626" stroke-width="1.5"/>
  <text x="64" y="166" fill="#991B1B" font-size="12" font-weight="700">Raw Linux Hardware Data</text>
  <text x="64" y="186" fill="#7F1D1D" font-size="10.5">(Sensitive — Never Stored)</text>
  <text x="64" y="212" fill="#334155" font-size="10.5">• DIMM Serial / Asset / Part #</text>
  <text x="64" y="232" fill="#334155" font-size="10.5">• Network MAC addresses</text>
  <text x="64" y="252" fill="#334155" font-size="10.5">• DMI product_serial / UUID</text>
  <text x="64" y="272" fill="#334155" font-size="10.5">• Disk SERIAL / WWN</text>
  <text x="64" y="292" fill="#334155" font-size="10.5">• Hostname, Username, IPs</text>
  <text x="64" y="324" fill="#B91C1C" font-size="9.8" class="mono">snapshots/ gitignored on disk</text>

  <line x1="284" y1="248" x2="322" y2="248" stroke="#059669" stroke-width="2.4" marker-end="url(#arrow-emerald)"/>

  <!-- Sub-box 2: Parse-Time Drop + Redaction -->
  <rect x="326" y="142" width="248" height="214" rx="9" fill="#FFFFFF" stroke="#0891B2" stroke-width="1.6" filter="url(#card-shadow)"/>
  <text x="342" y="166" fill="#155E75" font-size="12" font-weight="700">Parse-Time Drop + redact()</text>
  <text x="342" y="190" fill="#334155" font-size="10.5">1. Parsers drop serials &amp; MACs</text>
  <text x="342" y="208" fill="#334155" font-size="10.5">   before ToolEnvelope creation</text>
  <text x="342" y="232" fill="#334155" font-size="10.5">2. redact() replaces:</text>
  <text x="342" y="250" fill="#0E7490" font-size="10" class="mono">   MACs (3 formats), UUIDs,</text>
  <text x="342" y="266" fill="#0E7490" font-size="10" class="mono">   IPv4, IPv6 (stdlib valid),</text>
  <text x="342" y="282" fill="#0E7490" font-size="10" class="mono">   hostname, user, machine-id</text>
  <text x="342" y="310" fill="#059669" font-size="10" font-weight="700">Preserves HH:MM:SS timestamps!</text>
  <text x="342" y="332" fill="#475569" font-size="9.8" class="mono">Applied to API, /export &amp; --log</text>

  <line x1="574" y1="248" x2="612" y2="248" stroke="#2563EB" stroke-width="2.4" marker-end="url(#arrow-blue)"/>

  <!-- Sub-box 3: Local Consumers -->
  <rect x="616" y="142" width="240" height="214" rx="9" fill="#EFF6FF" stroke="#2563EB" stroke-width="1.5"/>
  <text x="632" y="166" fill="#1E3A8A" font-size="12" font-weight="700">Local-Only Consumers</text>
  <text x="632" y="192" fill="#334155" font-size="10.5">• Local Ollama (127.0.0.1:11434)</text>
  <text x="632" y="214" fill="#334155" font-size="10.5">• CLI stdout (ephemeral)</text>
  <text x="632" y="236" fill="#334155" font-size="10.5">• FastAPI (127.0.0.1:8765)</text>
  <text x="632" y="258" fill="#334155" font-size="10.5">• React UI (in-memory only)</text>
  <text x="632" y="280" fill="#334155" font-size="10.5">• Opt-in --log &amp; /export</text>
  <text x="632" y="302" fill="#334155" font-size="10.5">  (explicitly redacted)</text>
  <text x="632" y="332" fill="#1D4ED8" font-size="9.8" class="mono">No DB · No cookies · No analytics</text>

  <!-- Sub-box 4: Automated Privacy Audit -->
  <rect x="48" y="378" width="808" height="194" rx="9" fill="#FFFFFF" stroke="#059669" stroke-width="1.4"/>
  <text x="66" y="404" fill="#065F46" font-size="12.5" font-weight="700">Continuous Privacy Verification &amp; Realistic Residual Risks</text>
  <text x="66" y="428" fill="#334155" font-size="10.8">• <tspan font-weight="700">make privacy-scan</tspan> (scripts/privacy_scan.py): Scans all tracked files + full git history for local username, hostname, machine-id, MACs, and</text>
  <text x="66" y="446" fill="#334155" font-size="10.8">  DIMM serials (read locally from gitignored snapshots/dmidecode_memory.txt). Reports ONLY counts/filenames — never values. Result: <tspan font-weight="700" fill="#059669">0 hits</tspan>.</text>
  <text x="66" y="470" fill="#334155" font-size="10.8">• <tspan font-weight="700">No-Egress Socket Test</tspan> (tests/test_llm_ollama.py): Monkeypatches socket.socket.connect to assert zero non-loopback connections during tests.</text>
  <text x="66" y="494" fill="#334155" font-size="10.8">• <tspan font-weight="700">Throwaway Git-Repo Self-Test</tspan> (tests/test_hygiene_and_analysis.py): Plants fake hostname/MAC/serial in a temp commit and verifies detection.</text>
  <rect x="66" y="510" width="772" height="48" rx="6" fill="#FFFBEB" stroke="#F59E0B" stroke-width="1"/>
  <text x="80" y="530" fill="#92400E" font-size="10.3" font-weight="700">Realistic Residual Risks (Not "Zero Risk"):</text>
  <text x="80" y="547" fill="#78350F" font-size="10">Same-UID local processes can inspect loopback traffic or opt-in --log files; --allow-remote intentionally disables loopback guard with a warning.</text>

  <!-- Hard Wall / Blocked Egress -->
  <line x1="896" y1="96" x2="896" y2="592" stroke="#DC2626" stroke-width="3.5" stroke-dasharray="10,6"/>
  <rect x="916" y="96" width="256" height="496" rx="12" fill="#FEF2F2" stroke="#DC2626" stroke-width="1.8"/>
  <text x="1044" y="132" text-anchor="middle" fill="#991B1B" font-size="14" font-weight="700">BLOCKED EGRESS</text>
  <text x="1044" y="156" text-anchor="middle" fill="#DC2626" font-size="11" class="mono">LoopbackGuardError</text>

  <rect x="936" y="184" width="216" height="84" rx="8" fill="#FFFFFF" stroke="#FCA5A5" stroke-width="1.2"/>
  <text x="1044" y="212" text-anchor="middle" fill="#991B1B" font-size="12" font-weight="700">✗ Cloud LLM APIs</text>
  <text x="1044" y="232" text-anchor="middle" fill="#64748B" font-size="10.2">No OpenAI / Anthropic / Gemini</text>
  <text x="1044" y="250" text-anchor="middle" fill="#64748B" font-size="10.2">No API keys required</text>

  <rect x="936" y="288" width="216" height="84" rx="8" fill="#FFFFFF" stroke="#FCA5A5" stroke-width="1.2"/>
  <text x="1044" y="316" text-anchor="middle" fill="#991B1B" font-size="12" font-weight="700">✗ Remote Ollama Hosts</text>
  <text x="1044" y="336" text-anchor="middle" fill="#64748B" font-size="10.2">Non-loopback OLLAMA_HOST</text>
  <text x="1044" y="354" text-anchor="middle" fill="#64748B" font-size="10.2">refused by default</text>

  <rect x="936" y="392" width="216" height="84" rx="8" fill="#FFFFFF" stroke="#FCA5A5" stroke-width="1.2"/>
  <text x="1044" y="420" text-anchor="middle" fill="#991B1B" font-size="12" font-weight="700">✗ Telemetry &amp; Trackers</text>
  <text x="1044" y="440" text-anchor="middle" fill="#64748B" font-size="10.2">Zero external fonts/CDNs,</text>
  <text x="1044" y="458" text-anchor="middle" fill="#64748B" font-size="10.2">zero analytics beacons</text>

  <rect x="936" y="496" width="216" height="72" rx="8" fill="#FFFFFF" stroke="#FCA5A5" stroke-width="1.2"/>
  <text x="1044" y="524" text-anchor="middle" fill="#991B1B" font-size="12" font-weight="700">✗ Browser CSRF / Rebind</text>
  <text x="1044" y="544" text-anchor="middle" fill="#64748B" font-size="10.2">Evil Host / Origin -&gt; 403</text>
"""
    return w, h, wrap_svg(w, h, body)


# ---------------------------------------------------------------------------
# 09: EVALUATION PIPELINE & PROVENANCE
# ---------------------------------------------------------------------------
def svg_09_evaluation_pipeline() -> tuple[int, int, str]:
    w, h = 1200, 620
    body = f"""
  <rect x="0" y="0" width="{w}" height="{h}" fill="#F8FAFC"/>
  {header_banner(w, "9. Four-Tier Evaluation Pipeline & Provenance Architecture", "Strict separation of offline unit tests, deterministic in-sample fixtures, live smoke tests, and human-only held-out runs", "CONFIG_HASH PROVENANCE")}

  <!-- Tier 1 -->
  <rect x="34" y="102" width="264" height="236" rx="10" fill="#FFFFFF" stroke="#2563EB" stroke-width="1.6" filter="url(#card-shadow)"/>
  <rect x="34" y="102" width="264" height="34" rx="10" fill="#EFF6FF"/>
  <text x="50" y="124" fill="#1E3A8A" font-size="12.5" font-weight="700">Tier 1 · Offline Suite</text>
  <text x="50" y="156" fill="#0F172A" font-size="11.5" font-weight="700" class="mono">make test</text>
  <text x="50" y="178" fill="#334155" font-size="10.5">• 148 tests across 9 modules</text>
  <text x="50" y="196" fill="#334155" font-size="10.5">• FixtureRunner + stub LLMs</text>
  <text x="50" y="214" fill="#334155" font-size="10.5">• Safety denylist &amp; 212 fuzz cases</text>
  <text x="50" y="232" fill="#334155" font-size="10.5">• Zero Ollama, root, or network</text>
  <rect x="50" y="268" width="232" height="52" rx="6" fill="#ECFDF5" stroke="#059669" stroke-width="1.2"/>
  <text x="166" y="290" text-anchor="middle" fill="#065F46" font-size="12" font-weight="700">148 PASSED (~1.0 s)</text>
  <text x="166" y="308" text-anchor="middle" fill="#047857" font-size="10" class="mono">3 live tests deselected</text>

  <!-- Tier 2 -->
  <rect x="322" y="102" width="272" height="236" rx="10" fill="#FFFFFF" stroke="#0891B2" stroke-width="1.6" filter="url(#card-shadow)"/>
  <rect x="322" y="102" width="272" height="34" rx="10" fill="#ECFEFF"/>
  <text x="338" y="124" fill="#155E75" font-size="12.5" font-weight="700">Tier 2 · Fixture Benchmark</text>
  <text x="338" y="156" fill="#0F172A" font-size="11.5" font-weight="700" class="mono">scripts/eval.py --quick</text>
  <text x="338" y="178" fill="#334155" font-size="10.5">• 17 quick / 52 total YAML cases</text>
  <text x="338" y="196" fill="#334155" font-size="10.5">• Expected facts from envelopes</text>
  <text x="338" y="214" fill="#334155" font-size="10.5">• Strict pass / fallback / timeout / fail</text>
  <text x="338" y="232" fill="#334155" font-size="10.5">• SHA-256 config_hash + --resume</text>
  <rect x="338" y="268" width="240" height="52" rx="6" fill="#ECFEFF" stroke="#0891B2" stroke-width="1.2"/>
  <text x="458" y="290" text-anchor="middle" fill="#155E75" font-size="11.5" font-weight="700">88.2% Strict · 100% Grounded</text>
  <text x="458" y="308" text-anchor="middle" fill="#0E7490" font-size="9.5" class="mono">In-sample · 15 pass / 2 fallback</text>

  <!-- Tier 3 -->
  <rect x="618" y="102" width="260" height="236" rx="10" fill="#FFFFFF" stroke="#7C3AED" stroke-width="1.6" filter="url(#card-shadow)"/>
  <rect x="618" y="102" width="260" height="34" rx="10" fill="#F5F3FF"/>
  <text x="634" y="124" fill="#4C1D95" font-size="12.5" font-weight="700">Tier 3 · Live Integration</text>
  <text x="634" y="156" fill="#0F172A" font-size="11.5" font-weight="700" class="mono">make test-live</text>
  <text x="634" y="178" fill="#334155" font-size="10.5">• 3 @pytest.mark.live tests</text>
  <text x="634" y="196" fill="#334155" font-size="10.5">• Live local qwen3:4b tool calling</text>
  <text x="634" y="214" fill="#334155" font-size="10.5">• RAM upgrade reasoning test</text>
  <text x="634" y="232" fill="#334155" font-size="10.5">• Real host NVMe + dual GPU test</text>
  <rect x="634" y="268" width="228" height="52" rx="6" fill="#F5F3FF" stroke="#7C3AED" stroke-width="1.2"/>
  <text x="748" y="290" text-anchor="middle" fill="#4C1D95" font-size="12" font-weight="700">3 / 3 PASSED (2m 53s)</text>
  <text x="748" y="308" text-anchor="middle" fill="#6D28D9" font-size="10" class="mono">Real Ollama + real host</text>

  <!-- Tier 4 -->
  <rect x="902" y="102" width="264" height="236" rx="10" fill="#FFFFFF" stroke="#D97706" stroke-width="1.6" filter="url(#card-shadow)"/>
  <rect x="902" y="102" width="264" height="34" rx="10" fill="#FFFBEB"/>
  <text x="918" y="124" fill="#92400E" font-size="12.5" font-weight="700">Tier 4 · Human Held-Out</text>
  <text x="918" y="156" fill="#0F172A" font-size="11.5" font-weight="700" class="mono">make heldout -&gt; eval</text>
  <text x="918" y="178" fill="#334155" font-size="10.5">• Human-authored only (no AI)</text>
  <text x="918" y="196" fill="#334155" font-size="10.5">• Written without seeing outputs</text>
  <text x="918" y="214" fill="#334155" font-size="10.5">• Run once on frozen commit</text>
  <text x="918" y="232" fill="#334155" font-size="10.5">• Target: 10+ real-host questions</text>
  <rect x="918" y="268" width="232" height="52" rx="6" fill="#FFFBEB" stroke="#D97706" stroke-width="1.2"/>
  <text x="1034" y="290" text-anchor="middle" fill="#92400E" font-size="11.5" font-weight="700">1-Question Pilot Only</text>
  <text x="1034" y="308" text-anchor="middle" fill="#B45309" font-size="9.5" class="mono">10+ blank template ready</text>

  <!-- Bottom Provenance & Scoring Engine -->
  <rect x="34" y="370" width="1132" height="218" rx="10" fill="#0F1D3A" stroke="#38BDF8" stroke-width="1.6"/>
  <text x="56" y="400" fill="#67E8F9" font-size="13.5" font-weight="700">ANTI-CONTAMINATION &amp; PROVENANCE CONTROLS IN scripts/eval.py &amp; UI ANALYTICS</text>

  <rect x="56" y="418" width="346" height="148" rx="8" fill="#132645" stroke="#38BDF8" stroke-width="1.1"/>
  <text x="72" y="442" fill="#F8FAFC" font-size="12" font-weight="700">1. Config-Hash Provenance</text>
  <text x="72" y="464" fill="#CBD5E1" font-size="10.4">SHA-256 over model, temp, num_ctx,</text>
  <text x="72" y="482" fill="#CBD5E1" font-size="10.4">num_predict, repeat_penalty, think,</text>
  <text x="72" y="500" fill="#CBD5E1" font-size="10.4">and system_v1.md digest.</text>
  <text x="72" y="524" fill="#67E8F9" font-size="10" class="mono">Current uniform hash: 445b7b0267ed</text>
  <text x="72" y="544" fill="#FDE68A" font-size="10">--resume refuses mismatched hashes!</text>

  <rect x="424" y="418" width="346" height="148" rx="8" fill="#132645" stroke="#10B981" stroke-width="1.1"/>
  <text x="440" y="442" fill="#F8FAFC" font-size="12" font-weight="700">2. Strict Outcome Taxonomy</text>
  <text x="440" y="464" fill="#6EE7B7" font-size="10.5" class="mono">pass (15): model grounded directly</text>
  <text x="440" y="484" fill="#FDE68A" font-size="10.5" class="mono">raw_facts_fallback (2): safe rescue</text>
  <text x="440" y="504" fill="#FCA5A5" font-size="10.5" class="mono">timeout (0): regen timed out</text>
  <text x="440" y="524" fill="#FCA5A5" font-size="10.5" class="mono">fail (0): wrong facts/leak/injection</text>
  <text x="440" y="546" fill="#CBD5E1" font-size="10">Fallbacks NEVER inflate strict pass rate</text>

  <rect x="792" y="418" width="352" height="148" rx="8" fill="#132645" stroke="#A78BFA" stroke-width="1.1"/>
  <text x="808" y="442" fill="#F8FAFC" font-size="12" font-weight="700">3. Strict Artifact Isolation</text>
  <text x="808" y="464" fill="#CBD5E1" font-size="10.4">• data/eval_latest.json (uniform quick)</text>
  <text x="808" y="484" fill="#CBD5E1" font-size="10.4">• data/eval_run1_mixed_config.json</text>
  <text x="808" y="502" fill="#FDE68A" font-size="10">  (archived separately — non-comparable)</text>
  <text x="808" y="524" fill="#CBD5E1" font-size="10.4">• data/heldout_latest.json (1-q pilot)</text>
  <text x="808" y="546" fill="#C4B5FD" font-size="10" class="mono">human_reviewed: false stamped visibly</text>
"""
    return w, h, wrap_svg(w, h, body)


# ---------------------------------------------------------------------------
# 10: API INTERACTION & SECURITY MIDDLEWARE DIAGRAM
# ---------------------------------------------------------------------------
def svg_10_api_interaction() -> tuple[int, int, str]:
    w, h = 1200, 620
    routes = [
        ("GET", "/health", "Status, version, model, loopback flag, scenario count", "#059669"),
        ("GET", "/scenarios", "Lists 'real' + 11 sanitized fixture scenarios", "#059669"),
        ("GET", "/tools", "Catalog of all 10 typed tools, enum args & cache TTL", "#059669"),
        ("GET", "/tools/{tool_name}", "Run 1 validated tool (?scenario=&bus=); no sudo over HTTP", "#0891B2"),
        ("GET", "/safety", "Static argv registry, sudo rule, file allow-list, blocked log", "#0891B2"),
        ("GET", "/doctor", "Binary readiness, root-data check, loopback & Ollama health", "#0891B2"),
        ("POST", "/chat", "Session-scoped Orchestrator.ask() + trace, flags & telemetry", "#7C3AED"),
        ("GET", "/eval/latest", "Uniform eval_latest.json + explicit in-sample caveat", "#2563EB"),
        ("GET", "/eval/heldout", "Held-out status (1-q pilot or 'not_run_yet')", "#2563EB"),
        ("GET", "/eval/archive", "52/17 YAML catalog stats & non-comparable Run 1 archive", "#2563EB"),
    ]
    route_svg = []
    ry = 112
    for method, path, desc, col in routes:
        badge_bg = "#F5F3FF" if method == "POST" else "#ECFDF5"
        badge_fg = "#6D28D9" if method == "POST" else "#047857"
        route_svg.append(f"""
  <rect x="466" y="{ry}" width="700" height="42" rx="6" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="1.1"/>
  <rect x="476" y="{ry + 9}" width="52" height="24" rx="4" fill="{badge_bg}" stroke="{badge_fg}" stroke-width="1"/>
  <text x="502" y="{ry + 25}" text-anchor="middle" fill="{badge_fg}" font-size="10.5" font-weight="700" class="mono">{method}</text>
  <text x="542" y="{ry + 25}" fill="#0F172A" font-size="11.5" font-weight="700" class="mono">{path}</text>
  <text x="726" y="{ry + 25}" fill="#475569" font-size="10.5">{desc}</text>
""")
        ry += 48

    body = f"""
  <rect x="0" y="0" width="{w}" height="{h}" fill="#F8FAFC"/>
  {header_banner(w, "10. Loopback FastAPI Surface & Security Middleware", "hwassistant/web/security.py + api.py — DNS-rebinding & CSRF defenses protecting all 10 local endpoints", "127.0.0.1:8765 · 10 ROUTES")}

  <!-- Left: Request + Middleware Gate -->
  <rect x="34" y="112" width="388" height="216" rx="10" fill="#FEF2F2" stroke="#DC2626" stroke-width="1.6"/>
  <text x="52" y="138" fill="#991B1B" font-size="13" font-weight="700">LoopbackSecurityMiddleware</text>
  <text x="52" y="162" fill="#334155" font-size="10.8">1. <tspan font-weight="700">Host Header Allow-List</tspan> (DNS Rebinding):</text>
  <text x="52" y="180" fill="#7F1D1D" font-size="10" class="mono">   127.0.0.1 | localhost | [::1] only -&gt; else 403</text>
  <text x="52" y="204" fill="#334155" font-size="10.8">2. <tspan font-weight="700">Non-GET Origin / Referer Gate</tspan> (CSRF):</text>
  <text x="52" y="222" fill="#7F1D1D" font-size="10" class="mono">   Remote Origin/Referer on POST -&gt; HTTP 403</text>
  <text x="52" y="246" fill="#334155" font-size="10.8">3. <tspan font-weight="700">Hardened Response Headers</tspan>:</text>
  <text x="52" y="264" fill="#0F172A" font-size="10" class="mono">   X-Content-Type-Options: nosniff</text>
  <text x="52" y="280" fill="#0F172A" font-size="10" class="mono">   X-Frame-Options: DENY · Cache-Control: no-store</text>
  <text x="52" y="306" fill="#DC2626" font-size="10" font-weight="700">No wildcard CORS · No cookies · No /docs or /openapi.json</text>

  <rect x="34" y="352" width="388" height="236" rx="10" fill="#EFF6FF" stroke="#2563EB" stroke-width="1.5"/>
  <text x="52" y="378" fill="#1E3A8A" font-size="13" font-weight="700">Shared Core Reuse &amp; Privacy Rules</text>
  <text x="52" y="404" fill="#334155" font-size="10.8">• Zero duplicated logic: wraps existing Orchestrator,</text>
  <text x="52" y="422" fill="#334155" font-size="10.8">  ToolRegistry, RealRunner, FixtureRunner, AppConfig.</text>
  <text x="52" y="448" fill="#334155" font-size="10.8">• Read-only over HTTP: only POST /chat mutates</text>
  <text x="52" y="466" fill="#334155" font-size="10.8">  in-memory session history (cleared on restart).</text>
  <text x="52" y="492" fill="#334155" font-size="10.8">• Never invokes sudo over HTTP on real scenario.</text>
  <text x="52" y="518" fill="#334155" font-size="10.8">• Every response passes redact_payload() before JSON.</text>
  <text x="52" y="548" fill="#059669" font-size="10.5" font-weight="700" class="mono">• Invalid tool/arg -&gt; HTTP 400 + BlockedAttemptLog</text>
  <text x="52" y="568" fill="#2563EB" font-size="10" class="mono">• Verified by tests/test_web_api.py (16 tests)</text>

  <!-- Arrow Middleware -> Routes -->
  <line x1="422" y1="220" x2="462" y2="220" stroke="#0891B2" stroke-width="2.5" marker-end="url(#arrow-cyan)"/>
  <line x1="422" y1="450" x2="462" y2="450" stroke="#2563EB" stroke-width="2.5" marker-end="url(#arrow-blue)"/>

  {"".join(route_svg)}
"""
    return w, h, wrap_svg(w, h, body)


# ---------------------------------------------------------------------------
# 11: DEPLOYMENT & LOCAL SETUP TOPOLOGY
# ---------------------------------------------------------------------------
def svg_11_deployment_setup() -> tuple[int, int, str]:
    w, h = 1200, 560
    body = f"""
  <rect x="0" y="0" width="{w}" height="{h}" fill="#F8FAFC"/>
  {header_banner(w, "11. Local Deployment & Independent Reproducibility Topology", "Two zero-credential paths: 10-second offline verification vs complete local Ollama live deployment", "NO API KEYS REQUIRED")}

  <!-- Left Path: Offline Fresh Clone -->
  <rect x="34" y="102" width="548" height="426" rx="12" fill="#EFF6FF" stroke="#2563EB" stroke-width="1.6"/>
  <rect x="34" y="102" width="548" height="36" rx="12" fill="#1E3A8A"/>
  <rect x="34" y="126" width="548" height="12" fill="#1E3A8A"/>
  <text x="54" y="125" fill="#F8FAFC" font-size="13" font-weight="700">PATH A · OFFLINE EVALUATION (NO OLLAMA · NO ROOT · 9–11 s)</text>

  <rect x="54" y="156" width="508" height="72" rx="8" fill="#FFFFFF" stroke="#2563EB" stroke-width="1.2"/>
  <text x="70" y="178" fill="#0F172A" font-size="12" font-weight="700">1. Clone &amp; Bootstrap Pinned Venv</text>
  <text x="70" y="198" fill="#1E40AF" font-size="10.5" class="mono">git clone https://github.com/SVSS13/linux-hardware-assistant.git</text>
  <text x="70" y="216" fill="#1E40AF" font-size="10.5" class="mono">make setup   # Python 3.13 .venv + requirements.txt (9–11 s)</text>

  <line x1="308" y1="228" x2="308" y2="252" stroke="#2563EB" stroke-width="2" marker-end="url(#arrow-blue)"/>

  <rect x="54" y="256" width="508" height="84" rx="8" fill="#FFFFFF" stroke="#059669" stroke-width="1.2"/>
  <text x="70" y="278" fill="#0F172A" font-size="12" font-weight="700">2. Run Offline Test Suite &amp; Privacy Audit</text>
  <text x="70" y="298" fill="#047857" font-size="10.5" class="mono">make test          # 148 passed, 3 live deselected (~1 s)</text>
  <text x="70" y="316" fill="#047857" font-size="10.5" class="mono">make privacy-scan  # 0 leak hits across files &amp; git history</text>
  <text x="70" y="332" fill="#64748B" font-size="9.8">Uses 11 sanitized fixtures + stub LLMs — zero network egress during tests</text>

  <line x1="308" y1="340" x2="308" y2="364" stroke="#059669" stroke-width="2" marker-end="url(#arrow-emerald)"/>

  <rect x="54" y="368" width="508" height="72" rx="8" fill="#FFFFFF" stroke="#7C3AED" stroke-width="1.2"/>
  <text x="70" y="390" fill="#0F172A" font-size="12" font-weight="700">3. Verify Frontend Production Bundle</text>
  <text x="70" y="410" fill="#6D28D9" font-size="10.5" class="mono">npm --prefix frontend install &amp;&amp; npm --prefix frontend run build</text>
  <text x="70" y="428" fill="#64748B" font-size="9.8">Strict tsc + Vite build (92.3 kB main + 5.5 kB &amp; 3.3 kB lazy chunks gzip)</text>

  <rect x="54" y="456" width="508" height="54" rx="8" fill="#ECFDF5" stroke="#059669" stroke-width="1.3"/>
  <text x="308" y="479" text-anchor="middle" fill="#065F46" font-size="11.5" font-weight="700">Verifies safety, parsers, verifier, API middleware &amp; UI build</text>
  <text x="308" y="497" text-anchor="middle" fill="#047857" font-size="10" class="mono">Requires only Python 3.13 + Git (+ Node 20 for UI build)</text>

  <!-- Right Path: Full Local Live Runtime -->
  <rect x="618" y="102" width="548" height="426" rx="12" fill="#F0FDFA" stroke="#0891B2" stroke-width="1.6"/>
  <rect x="618" y="102" width="548" height="36" rx="12" fill="#0F1D3A"/>
  <rect x="618" y="126" width="548" height="12" fill="#0F1D3A"/>
  <text x="638" y="125" fill="#67E8F9" font-size="13" font-weight="700">PATH B · INDEPENDENT LIVE RUNTIME (LOCAL OLLAMA)</text>

  <rect x="638" y="156" width="508" height="72" rx="8" fill="#FFFFFF" stroke="#0891B2" stroke-width="1.2"/>
  <text x="654" y="178" fill="#0F172A" font-size="12" font-weight="700">1. Install Ollama Locally &amp; Pull Documented Model</text>
  <text x="654" y="198" fill="#0E7490" font-size="10.5" class="mono">ollama pull qwen3:4b   # ~2.5 GB disk, 127.0.0.1:11434</text>
  <text x="654" y="216" fill="#64748B" font-size="9.8">Optional: install narrow sudoers.d rule OR capture --dmidecode-file</text>

  <line x1="892" y1="228" x2="892" y2="252" stroke="#0891B2" stroke-width="2" marker-end="url(#arrow-cyan)"/>

  <!-- Local Processes Box -->
  <rect x="638" y="256" width="160" height="114" rx="8" fill="#FFFFFF" stroke="#2563EB" stroke-width="1.3"/>
  <text x="718" y="279" text-anchor="middle" fill="#1E3A8A" font-size="11.5" font-weight="700">Terminal 1 · CLI</text>
  <text x="718" y="300" text-anchor="middle" fill="#1E40AF" font-size="10" class="mono">make chat</text>
  <text x="718" y="318" text-anchor="middle" fill="#475569" font-size="9.5">hwassistant ask</text>
  <text x="718" y="336" text-anchor="middle" fill="#475569" font-size="9.5">hwassistant doctor</text>
  <text x="718" y="356" text-anchor="middle" fill="#059669" font-size="9.5" class="mono">Primary UI</text>

  <rect x="812" y="256" width="160" height="114" rx="8" fill="#FFFFFF" stroke="#0891B2" stroke-width="1.3"/>
  <text x="892" y="279" text-anchor="middle" fill="#155E75" font-size="11.5" font-weight="700">Terminal 2 · API</text>
  <text x="892" y="300" text-anchor="middle" fill="#0E7490" font-size="10" class="mono">make api</text>
  <text x="892" y="318" text-anchor="middle" fill="#475569" font-size="9.5">uvicorn FastAPI</text>
  <text x="892" y="336" text-anchor="middle" fill="#475569" font-size="9.5">127.0.0.1:8765</text>
  <text x="892" y="356" text-anchor="middle" fill="#0891B2" font-size="9.5" class="mono">Loopback MW</text>

  <rect x="986" y="256" width="160" height="114" rx="8" fill="#FFFFFF" stroke="#7C3AED" stroke-width="1.3"/>
  <text x="1066" y="279" text-anchor="middle" fill="#4C1D95" font-size="11.5" font-weight="700">Terminal 3 · Web</text>
  <text x="1066" y="300" text-anchor="middle" fill="#6D28D9" font-size="10" class="mono">make web</text>
  <text x="1066" y="318" text-anchor="middle" fill="#475569" font-size="9.5">Vite Dev Server</text>
  <text x="1066" y="336" text-anchor="middle" fill="#475569" font-size="9.5">127.0.0.1:5173</text>
  <text x="1066" y="356" text-anchor="middle" fill="#7C3AED" font-size="9.5" class="mono">/api -&gt; :8765</text>

  <line x1="892" y1="370" x2="892" y2="394" stroke="#0891B2" stroke-width="2" marker-end="url(#arrow-cyan)"/>

  <rect x="638" y="398" width="508" height="112" rx="8" fill="#0F1D3A" stroke="#22D3EE" stroke-width="1.3"/>
  <text x="656" y="422" fill="#67E8F9" font-size="12" font-weight="700">Live Validation &amp; Reproducible Benchmarks</text>
  <text x="656" y="445" fill="#E2E8F0" font-size="10.4" class="mono">make test-live    # 3 live Ollama + real host tests (2m 53s)</text>
  <text x="656" y="465" fill="#E2E8F0" font-size="10.4" class="mono">make eval-quick   # 17 fixture cases x 1 run (config_hash)</text>
  <text x="656" y="485" fill="#A7F3D0" font-size="10.4" class="mono">make heldout      # Author 10+ human real-machine questions</text>
"""
    return w, h, wrap_svg(w, h, body)


DIAGRAMS = [
    ("00_cover_illustration.png", svg_00_cover),
    ("01_system_architecture.png", svg_01_system_architecture),
    ("02_frontend_backend_model.png", svg_02_frontend_backend_model),
    ("03_hardware_discovery_pipeline.png", svg_03_hardware_discovery),
    ("04_llm_request_lifecycle.png", svg_04_llm_lifecycle),
    ("05_tool_orchestration_workflow.png", svg_05_tool_orchestration),
    ("06_grounding_verification_workflow.png", svg_06_grounding_verification),
    ("07_safety_injection_layers.png", svg_07_safety_layers),
    ("08_data_flow_privacy_boundaries.png", svg_08_data_flow_privacy),
    ("09_evaluation_pipeline.png", svg_09_evaluation_pipeline),
    ("10_api_interaction_diagram.png", svg_10_api_interaction),
    ("11_deployment_local_setup.png", svg_11_deployment_setup),
]


def render_all() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tmp_base = ROOT / ".tmp_diagram_render"
    tmp_base.mkdir(exist_ok=True)
    try:
        for filename, builder in DIAGRAMS:
            width, height, html = builder()
            html_path = tmp_base / f"{Path(filename).stem}.html"
            profile_dir = tmp_base / f"profile_{Path(filename).stem}"
            out_path = OUT_DIR / filename
            html_path.write_text(html, encoding="utf-8")

            cmd = [
                CHROMIUM,
                "--headless=new",
                "--disable-gpu",
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-crash-reporter",
                "--hide-scrollbars",
                "--force-device-scale-factor=2",
                f"--user-data-dir={profile_dir}",
                f"--window-size={width},{height}",
                f"--screenshot={out_path}",
                html_path.as_uri(),
            ]
            env = {
                "PATH": "/usr/bin:/bin",
                "HOME": str(tmp_base),
                "XDG_CONFIG_HOME": str(tmp_base / "xdg_config"),
                "XDG_CACHE_HOME": str(tmp_base / "xdg_cache"),
            }
            proc = subprocess.run(cmd, env=env, capture_output=True, text=True, check=False)
            if proc.returncode != 0 or not out_path.exists():
                raise RuntimeError(
                    f"Chromium failed rendering {filename} (rc={proc.returncode}): {proc.stderr[-500:]}"
                )
            size_kb = out_path.stat().st_size / 1024.0
            print(f"Rendered {out_path.relative_to(ROOT)} ({width}x{height} @2x, {size_kb:.1f} KB)")
    finally:
        shutil.rmtree(tmp_base, ignore_errors=True)


if __name__ == "__main__":
    render_all()
