"""Command-line interface (`chat`, `ask`, `doctor`) powered by Typer and Rich."""

from __future__ import annotations

import getpass
import json
import os
import socket
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from hwassistant.config import PROJECT_ROOT, AppConfig, load_config
from hwassistant.llm.base import LLMClient
from hwassistant.llm.ollama import (
    LoopbackGuardError,
    OllamaClient,
    OllamaUnavailableError,
    validate_ollama_host,
)
from hwassistant.orchestrator import Orchestrator, TurnResult
from hwassistant.safety.redact import redact, redact_structure
from hwassistant.safety.registry import COMMAND_REGISTRY
from hwassistant.safety.runner import CommandRunner, FixtureRunner, RealRunner
from hwassistant.tools import build_default_registry

FIXTURES_DIR = PROJECT_ROOT / "tests" / "fixtures"

app = typer.Typer(
    name="hwassistant",
    help="Local-only Linux hardware Q&A assistant (Ollama + allow-listed read-only tools).",
    no_args_is_help=True,
)
console = Console()


def list_available_scenarios() -> list[str]:
    if not FIXTURES_DIR.is_dir():
        return []
    return sorted(p.name for p in FIXTURES_DIR.iterdir() if (p / "manifest.json").is_file())


def build_runner(
    *,
    scenario: str | None = None,
    dmidecode_file: Path | None = None,
    cfg: AppConfig | None = None,
) -> CommandRunner:
    app_cfg = cfg or load_config()
    if scenario:
        scenario_dir = FIXTURES_DIR / scenario
        if not scenario_dir.is_dir():
            available = ", ".join(list_available_scenarios())
            raise typer.BadParameter(
                f"Unknown scenario {scenario!r}. Available: {available}"
            )
        return FixtureRunner(
            scenario_dir,
            timeout_seconds=app_cfg.safety.command_timeout_seconds,
            max_output_bytes=app_cfg.safety.max_output_bytes,
            dmidecode_snapshot_path=dmidecode_file,
        )
    return RealRunner(
        timeout_seconds=app_cfg.safety.command_timeout_seconds,
        max_output_bytes=app_cfg.safety.max_output_bytes,
        dmidecode_snapshot_path=dmidecode_file,
    )


def build_llm_client(
    *,
    cfg: AppConfig,
    model_override: str | None = None,
    allow_remote: bool = False,
) -> LLMClient:
    return OllamaClient(
        host=cfg.llm.host,
        model=model_override or cfg.llm.model,
        temperature=cfg.llm.temperature,
        num_ctx=cfg.llm.num_ctx,
        num_predict=cfg.llm.num_predict,
        repeat_penalty=cfg.llm.repeat_penalty,
        keep_alive=cfg.llm.keep_alive,
        think=cfg.llm.think,
        timeout_seconds=cfg.llm.request_timeout_seconds,
        readiness_retries=cfg.llm.readiness_retries,
        readiness_backoff_seconds=cfg.llm.readiness_backoff_seconds,
        allow_remote=allow_remote,
    )


def _local_redaction_literals() -> list[str]:
    literals: list[str] = []
    try:
        user = getpass.getuser()
        if user:
            literals.extend([user, f"/home/{user}"])
    except Exception:
        pass
    try:
        host = socket.gethostname()
        if host:
            literals.append(host)
    except Exception:
        pass
    return literals


def _append_redacted_log(log_path: Path, result: TurnResult) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    record = redact_structure(
        {
            "timestamp_utc": datetime.now(UTC).isoformat(),
            "question": result.question,
            "answer": result.answer,
            "tools": [t.tool for t in result.tool_trace],
            "verification": result.verification.model_dump(),
            "flags": result.flags.model_dump(),
            "telemetry": result.telemetry.model_dump(),
        },
        extra_literals=_local_redaction_literals(),
    )
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=True) + "\n")


def _export_redacted_transcript(
    turns: list[TurnResult],
    dest: Path,
) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    literals = _local_redaction_literals()
    if dest.suffix.lower() == ".json":
        payload = redact_structure(
            [
                {
                    "question": t.question,
                    "answer": t.answer,
                    "tools": [tr.tool for tr in t.tool_trace],
                    "verification": t.verification.model_dump(),
                    "flags": t.flags.model_dump(),
                }
                for t in turns
            ],
            extra_literals=literals,
        )
        dest.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    else:
        lines = [
            "# Hardware Assistant Redacted Transcript",
            f"_Exported UTC: {datetime.now(UTC).isoformat()}_",
            "",
        ]
        for idx, t in enumerate(turns, 1):
            tools_str = ", ".join(tr.tool for tr in t.tool_trace) or "none"
            lines.append(f"## Turn {idx}")
            lines.append(f"**User:** {redact(t.question, extra_literals=literals)}")
            lines.append(f"**Tools:** `{tools_str}`")
            lines.append(f"**Assistant:** {redact(t.answer, extra_literals=literals)}")
            lines.append("")
        dest.write_text("\n".join(lines), encoding="utf-8")
    return dest


def run_doctor_checks(
    *,
    scenario: str | None = None,
    dmidecode_file: Path | None = None,
    allow_remote: bool = False,
    check_ollama: bool = True,
    probe_sudo: bool = True,
    cfg: AppConfig | None = None,
) -> dict[str, Any]:
    """Run environment, tool availability, root permission, loopback, and Ollama checks."""
    app_cfg = cfg or load_config()
    runner = build_runner(scenario=scenario, dmidecode_file=dmidecode_file, cfg=app_cfg)
    next_steps: list[str] = []

    # 1. Inspect required/optional Linux binaries.
    tools_status: list[dict[str, Any]] = []
    seen_bins: set[str] = set()
    for spec in COMMAND_REGISTRY.values():
        exe = spec.executable
        if exe in seen_bins:
            continue
        seen_bins.add(exe)
        found = runner.which(exe)
        tools_status.append(
            {
                "binary": exe,
                "available": found is not None,
                "path": found,
                "requires_sudo": spec.requires_sudo,
                "purpose": spec.description,
            }
        )
        if found is None and exe not in ("nvidia-smi",):
            next_steps.append(f"Optional/recommended tool `{exe}` is not installed (fallbacks will be used where available).")

    # 2. Root-only dmidecode / sudoers / snapshot status.
    running_as_root = os.geteuid() == 0 if hasattr(os, "geteuid") else False
    if running_as_root:
        next_steps.append("WARNING: Do not run hwassistant as root. Run as a regular user with the narrow sudoers rule or --dmidecode-file.")

    if dmidecode_file is not None:
        dmi_status = "snapshot" if dmidecode_file.is_file() else "snapshot_missing"
        if dmi_status == "snapshot_missing":
            next_steps.append(f"Snapshot file not found: {dmidecode_file}")
    elif probe_sudo or scenario is not None:
        res = runner.run_command("dmidecode_memory_sudo")
        dmi_status = res.status
        if res.status == "permission_denied":
            next_steps.append(
                "RAM slot layout and board max capacity require root (`dmidecode -t memory`). "
                "Install the narrow rule with `sudo visudo -f /etc/sudoers.d/hwassistant` "
                "or pass `--dmidecode-file snapshots/dmidecode_memory.txt`."
            )
    else:
        dmi_status = "not_probed"

    # 3. Loopback guard check.
    try:
        norm_host, is_remote = validate_ollama_host(app_cfg.llm.host, allow_remote=allow_remote)
        loopback_status = {
            "host": norm_host,
            "is_loopback": not is_remote,
            "allow_remote": allow_remote,
            "guard_status": "remote_override_warning" if is_remote else "loopback_enforced",
        }
    except LoopbackGuardError as exc:
        loopback_status = {
            "host": app_cfg.llm.host,
            "is_loopback": False,
            "allow_remote": allow_remote,
            "guard_status": f"blocked: {exc}",
        }
        next_steps.append("Set OLLAMA_HOST to a loopback address such as http://127.0.0.1:11434.")

    # 4. Ollama & model check.
    ollama_status: dict[str, Any] = {
        "checked": check_ollama,
        "reachable": None,
        "configured_model": app_cfg.llm.model,
        "fallback_model": app_cfg.llm.fallback_model,
        "model_installed": None,
        "installed_models": [],
        "error": None,
    }
    if check_ollama:
        try:
            client = OllamaClient(
                host=app_cfg.llm.host,
                model=app_cfg.llm.model,
                readiness_retries=2,
                readiness_backoff_seconds=0.2,
                allow_remote=allow_remote,
            )
            models = client.list_models()
            ollama_status["reachable"] = True
            ollama_status["installed_models"] = models
            installed = any(
                m == app_cfg.llm.model or m.startswith(app_cfg.llm.model + ":")
                for m in models
            )
            ollama_status["model_installed"] = installed
            if not installed:
                next_steps.append(
                    f"Configured model `{app_cfg.llm.model}` is not installed. Run `ollama pull {app_cfg.llm.model}`."
                )
        except (LoopbackGuardError, OllamaUnavailableError) as exc:
            ollama_status["reachable"] = False
            ollama_status["error"] = str(exc)
            next_steps.append("Start Ollama locally with `ollama serve` on 127.0.0.1:11434.")

    return {
        "mode": f"fixture:{scenario}" if scenario else "real",
        "running_as_root": running_as_root,
        "tools": tools_status,
        "root_data": {
            "command": "sudo -n /usr/sbin/dmidecode -t memory",
            "status": dmi_status,
            "snapshot_file": str(dmidecode_file) if dmidecode_file else None,
        },
        "loopback": loopback_status,
        "ollama": ollama_status,
        "blocked_attempts_count": runner.blocked_log.count(),
        "next_steps": next_steps,
    }


def _render_turn_result(
    result: TurnResult,
    *,
    show_prompt: bool,
    already_streamed: bool,
) -> None:
    if show_prompt and result.prompt_messages:
        prompt_json = json.dumps(result.prompt_messages, indent=2, ensure_ascii=True)
        console.print(Panel(prompt_json, title="Prompt sent to model (--show-prompt)", border_style="cyan"))

    if not already_streamed:
        console.print(result.answer)
    elif result.flags.answered_from_raw_facts or result.verification.regenerated:
        console.print()
        console.print(
            Panel(
                result.answer,
                title="Verified answer (replaced ungrounded draft)",
                border_style="yellow",
            )
        )
    else:
        console.print()

    tools_used = ", ".join(
        f"{t.tool}{'(cached)' if t.cache_hit else ''}" for t in result.tool_trace
    ) or "none"
    badge = (
        "[yellow]raw-facts fallback[/yellow]"
        if result.flags.answered_from_raw_facts
        else ("[green]verified[/green]" if result.verification.passed else "[red]unverified[/red]")
    )
    console.print(
        f"[dim]tools: {tools_used} | {badge} | "
        f"{result.telemetry.latency_ms:.0f} ms | "
        f"prompt_tok={result.telemetry.max_prompt_eval_count} eval_tok={result.telemetry.eval_count}[/dim]"
    )


def _execute_turn_with_ui(
    orch: Orchestrator,
    question: str,
    *,
    stream: bool,
    show_prompt: bool,
    log_path: Path | None,
) -> TurnResult:
    streamed_any = {"flag": False}

    with console.status("[bold cyan]Inspecting hardware...[/bold cyan]", spinner="dots") as status:
        def on_status(msg: str) -> None:
            if not streamed_any["flag"]:
                status.update(f"[bold cyan]{msg}[/bold cyan]")

        def on_token(chunk: str) -> None:
            if not streamed_any["flag"]:
                status.stop()
                streamed_any["flag"] = True
            console.print(chunk, end="", markup=False, highlight=False)

        result = orch.ask(
            question,
            on_status=on_status,
            on_token=on_token if stream else None,
            stream=stream,
        )

    _render_turn_result(
        result,
        show_prompt=show_prompt,
        already_streamed=streamed_any["flag"],
    )
    if log_path is not None:
        _append_redacted_log(log_path, result)
    return result


@app.command()
def ask(
    question: str = typer.Argument(..., help="Hardware question to ask about this Linux machine."),
    scenario: str | None = typer.Option(None, "--scenario", help="Run against a sanitized fixture scenario."),
    show_prompt: bool = typer.Option(False, "--show-prompt", help="Print exact messages sent to the model."),
    log: Path | None = typer.Option(None, "--log", help="Opt-in path to append redacted JSONL transcript."),
    dmidecode_file: Path | None = typer.Option(None, "--dmidecode-file", help="Path to a captured `dmidecode -t memory` snapshot."),
    allow_remote: bool = typer.Option(False, "--allow-remote", help="Allow non-loopback OLLAMA_HOST (prints warning)."),
    no_stream: bool = typer.Option(False, "--no-stream", help="Disable live token streaming."),
    model: str | None = typer.Option(None, "--model", help="Override Ollama model tag."),
) -> None:
    """Ask a single hardware question and exit."""
    cfg = load_config()
    try:
        runner = build_runner(scenario=scenario, dmidecode_file=dmidecode_file, cfg=cfg)
        llm = build_llm_client(cfg=cfg, model_override=model, allow_remote=allow_remote)
        orch = Orchestrator(llm=llm, runner=runner, config=cfg)
        _execute_turn_with_ui(
            orch,
            question,
            stream=not no_stream,
            show_prompt=show_prompt,
            log_path=log,
        )
    except (LoopbackGuardError, OllamaUnavailableError) as exc:
        console.print(f"[bold red]Error:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc


@app.command()
def chat(
    scenario: str | None = typer.Option(None, "--scenario", help="Run against a sanitized fixture scenario."),
    show_prompt: bool = typer.Option(False, "--show-prompt", help="Print exact messages sent to the model."),
    log: Path | None = typer.Option(None, "--log", help="Opt-in path to append redacted JSONL transcript."),
    dmidecode_file: Path | None = typer.Option(None, "--dmidecode-file", help="Path to a captured `dmidecode -t memory` snapshot."),
    allow_remote: bool = typer.Option(False, "--allow-remote", help="Allow non-loopback OLLAMA_HOST (prints warning)."),
    no_stream: bool = typer.Option(False, "--no-stream", help="Disable live token streaming."),
    model: str | None = typer.Option(None, "--model", help="Override Ollama model tag."),
) -> None:
    """Start an interactive hardware Q&A chat session."""
    cfg = load_config()
    try:
        runner = build_runner(scenario=scenario, dmidecode_file=dmidecode_file, cfg=cfg)
        llm = build_llm_client(cfg=cfg, model_override=model, allow_remote=allow_remote)
    except LoopbackGuardError as exc:
        console.print(f"[bold red]Error:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc

    registry = build_default_registry(blocked_log=runner.blocked_log)
    orch = Orchestrator(llm=llm, runner=runner, registry=registry, config=cfg)
    turns: list[TurnResult] = []
    tool_counts: dict[str, int] = {t.name: 0 for t in registry.definitions()}

    mode_label = f"fixture:{scenario}" if scenario else "real machine"
    console.print(
        Panel(
            f"Mode: [bold]{mode_label}[/bold] | Model: [bold]{model or cfg.llm.model}[/bold] | "
            f"Host: [bold]{cfg.llm.host}[/bold]\n"
            "Slash commands: [cyan]/tools[/cyan], [cyan]/export [path][/cyan], "
            "[cyan]/clear[/cyan], [cyan]/quit[/cyan]",
            title="Linux Hardware Assistant (Local Only)",
            border_style="green",
        )
    )

    while True:
        try:
            user_input = console.input("\n[bold green]you>[/bold green] ").strip()
        except (EOFError, KeyboardInterrupt):
            console.print("\nGoodbye.")
            break

        if not user_input:
            continue

        if user_input.startswith("/"):
            parts = user_input.split(maxsplit=1)
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            if cmd in ("/quit", "/exit"):
                console.print("Goodbye.")
                break
            if cmd == "/clear":
                orch.reset()
                turns.clear()
                console.print("[yellow]Conversation history and tool cache cleared.[/yellow]")
                continue
            if cmd == "/tools":
                table = Table(title="Registered Hardware Tools")
                table.add_column("Tool", style="cyan")
                table.add_column("Cache", style="magenta")
                table.add_column("Args", style="green")
                table.add_column("Calls", justify="right")
                table.add_column("Description")
                for tdef in registry.definitions():
                    args_str = ", ".join(
                        f"{k}={'|'.join(v)}" for k, v in tdef.enum_args.items()
                    ) or "none"
                    table.add_row(
                        tdef.name,
                        tdef.cache_class,
                        args_str,
                        str(tool_counts.get(tdef.name, 0)),
                        tdef.description,
                    )
                console.print(table)
                console.print(
                    f"[dim]Blocked tool/safety attempts this session: {runner.blocked_log.count()}[/dim]"
                )
                continue
            if cmd == "/export":
                default_name = f"transcript_{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}.md"
                dest = Path(arg) if arg else (PROJECT_ROOT / "transcripts" / default_name)
                saved = _export_redacted_transcript(turns, dest)
                console.print(f"[green]Exported REDACTED transcript to {saved}[/green]")
                continue

            console.print(f"[yellow]Unknown slash command: {cmd}. Use /tools, /export, /clear, or /quit.[/yellow]")
            continue

        try:
            res = _execute_turn_with_ui(
                orch,
                user_input,
                stream=not no_stream,
                show_prompt=show_prompt,
                log_path=log,
            )
            turns.append(res)
            for tr in res.tool_trace:
                tool_counts[tr.tool] = tool_counts.get(tr.tool, 0) + 1
        except OllamaUnavailableError as exc:
            console.print(f"[bold red]Ollama error:[/bold red] {exc}")


@app.command()
def doctor(
    scenario: str | None = typer.Option(None, "--scenario", help="Run doctor against a scenario fixture."),
    dmidecode_file: Path | None = typer.Option(None, "--dmidecode-file", help="Verify a captured dmidecode snapshot."),
    allow_remote: bool = typer.Option(False, "--allow-remote", help="Allow non-loopback OLLAMA_HOST."),
    no_ollama: bool = typer.Option(False, "--no-ollama", help="Skip live Ollama reachability check."),
    no_sudo_probe: bool = typer.Option(False, "--no-sudo-probe", help="Skip probing sudo -n dmidecode."),
    json_output: bool = typer.Option(False, "--json", help="Print doctor report as JSON."),
) -> None:
    """Inspect tool availability, root-only data readiness, loopback guard, and Ollama status."""
    report = run_doctor_checks(
        scenario=scenario,
        dmidecode_file=dmidecode_file,
        allow_remote=allow_remote,
        check_ollama=not no_ollama and scenario is None,
        probe_sudo=not no_sudo_probe,
    )
    if json_output:
        typer.echo(json.dumps(report, indent=2))
        return

    table = Table(title=f"hwassistant doctor ({report['mode']})")
    table.add_column("Binary", style="cyan")
    table.add_column("Status")
    table.add_column("Needs Root")
    table.add_column("Purpose")
    for item in report["tools"]:
        status_str = "[green]installed[/green]" if item["available"] else "[yellow]missing[/yellow]"
        root_str = "yes (narrow sudo -n)" if item["requires_sudo"] else "no"
        table.add_row(item["binary"], status_str, root_str, item["purpose"])
    console.print(table)

    console.print(
        f"[bold]Root-only RAM slots (`dmidecode -t memory`):[/bold] {report['root_data']['status']}"
    )
    console.print(
        f"[bold]Loopback guard:[/bold] {report['loopback']['guard_status']} ({report['loopback']['host']})"
    )
    ollama = report["ollama"]
    if ollama["checked"]:
        state = "[green]reachable[/green]" if ollama["reachable"] else "[red]unreachable[/red]"
        console.print(
            f"[bold]Ollama:[/bold] {state} | model={ollama['configured_model']} "
            f"(installed={ollama['model_installed']})"
        )
    else:
        console.print("[bold]Ollama:[/bold] skipped")

    if report["next_steps"]:
        console.print("\n[bold yellow]Next steps:[/bold yellow]")
        for step in report["next_steps"]:
            console.print(f"  - {step}")
    else:
        console.print("\n[bold green]All checks look good![/bold green]")


if __name__ == "__main__":
    app()
