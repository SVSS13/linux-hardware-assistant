"""Read-only + POST /chat local FastAPI backend reusing core orchestrator and tools."""

from __future__ import annotations

import getpass
import json
import socket
from collections import Counter
from pathlib import Path
from typing import Any

import yaml
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

from hwassistant import __version__
from hwassistant.cli import (
    FIXTURES_DIR,
    build_llm_client,
    build_runner,
    list_available_scenarios,
    run_doctor_checks,
)
from hwassistant.config import PROJECT_ROOT, AppConfig, load_config
from hwassistant.llm.base import LLMClient
from hwassistant.llm.ollama import (
    LoopbackGuardError,
    OllamaUnavailableError,
    validate_ollama_host,
)
from hwassistant.orchestrator import Orchestrator
from hwassistant.safety.allowlist import BlockedAttemptLog, ToolCallValidationError
from hwassistant.safety.redact import redact, redact_structure
from hwassistant.safety.registry import (
    ALLOWED_DMI_FILES,
    ALLOWED_FILE_PATTERNS,
    COMMAND_REGISTRY,
    SUDO_COMMAND_IDS,
)
from hwassistant.tools import build_default_registry
from hwassistant.web.security import LoopbackSecurityMiddleware

DATA_DIR = PROJECT_ROOT / "data"


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    scenario: str | None = None
    session_id: str = Field(default="default", min_length=1, max_length=64)
    reset: bool = False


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


def _validate_scenario_param(scenario: str | None) -> str | None:
    if scenario is None or scenario in ("", "real"):
        return None
    if scenario not in list_available_scenarios():
        raise HTTPException(
            status_code=400,
            detail=f"Unknown scenario {scenario!r}.",
        )
    return scenario


def _extract_derived_fields(tool_name: str, data: dict[str, Any]) -> dict[str, Any]:
    """Highlight computed / derived fields for the Tool Inspector page."""
    if tool_name == "get_memory":
        return {
            k: data[k]
            for k in ("upgrade_analysis", "dmi_source", "snapshot_age_seconds")
            if k in data
        }
    if tool_name == "get_storage":
        return {
            "disk_count": data.get("disk_count"),
            "has_nvme": data.get("has_nvme"),
            "media_types": [
                {"name": d.get("name"), "media_type": d.get("media_type"), "size_gb": d.get("size_gb")}
                for d in (data.get("disks") or [])
            ],
        }
    if tool_name == "get_gpu":
        return {
            "gpu_count": data.get("gpu_count"),
            "is_hybrid": data.get("is_hybrid"),
            "gpus": [
                {
                    "vendor": g.get("vendor"),
                    "model": g.get("model"),
                    "kind": g.get("kind"),
                    "vram_mib": g.get("vram_mib"),
                }
                for g in (data.get("gpus") or [])
            ],
        }
    if tool_name == "get_battery":
        return {
            "battery_count": data.get("battery_count"),
            "health": [
                {
                    "name": b.get("name"),
                    "capacity_percent": b.get("capacity_percent"),
                    "health_percent": b.get("health_percent"),
                    "cycle_count": b.get("cycle_count"),
                }
                for b in (data.get("batteries") or [])
            ],
        }
    if tool_name == "get_cpu":
        return {
            k: data.get(k)
            for k in ("model_name", "architecture", "physical_cores", "logical_threads", "max_mhz", "features")
            if k in data
        }
    return {}


def create_app(
    *,
    config: AppConfig | None = None,
    llm_factory: Any = None,
    data_dir: Path | None = None,
) -> FastAPI:
    """Create a configured loopback-secured FastAPI application."""
    cfg = config or load_config()
    resolved_data_dir = data_dir or DATA_DIR
    blocked_log = BlockedAttemptLog(max_entries=cfg.safety.blocked_log_max_entries)
    sessions: dict[str, Orchestrator] = {}

    api = FastAPI(
        title="Linux Hardware Assistant API",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    api.add_middleware(LoopbackSecurityMiddleware)

    def _get_llm() -> LLMClient:
        if llm_factory is not None:
            return llm_factory()
        return build_llm_client(cfg=cfg, allow_remote=False)

    def _get_orchestrator(session_id: str, scenario: str | None) -> Orchestrator:
        key = f"{session_id}::{scenario or 'real'}"
        if key not in sessions:
            runner = build_runner(scenario=scenario, cfg=cfg)
            runner.blocked_log = blocked_log
            registry = build_default_registry(blocked_log=blocked_log)
            sessions[key] = Orchestrator(
                llm=_get_llm(),
                runner=runner,
                registry=registry,
                config=cfg,
            )
        return sessions[key]

    @api.get("/health")
    def get_health() -> dict[str, Any]:
        return {
            "status": "ok",
            "version": __version__,
            "model": cfg.llm.model,
            "ollama_host": cfg.llm.host,
            "loopback_only": True,
            "scenarios_count": len(list_available_scenarios()),
        }

    @api.get("/scenarios")
    def get_scenarios() -> dict[str, Any]:
        items: list[dict[str, str]] = [
            {
                "id": "real",
                "name": "Real Machine (local host)",
                "description": "Live read-only inspection on this Linux machine (redacted for display).",
            }
        ]
        for scen in list_available_scenarios():
            manifest_path = FIXTURES_DIR / scen / "manifest.json"
            desc = ""
            if manifest_path.is_file():
                try:
                    desc = str(json.loads(manifest_path.read_text(encoding="utf-8")).get("description", ""))
                except Exception:
                    desc = ""
            items.append({"id": scen, "name": scen, "description": desc})
        return {"scenarios": items}

    @api.get("/doctor")
    def get_doctor(
        scenario: str | None = Query(default=None),
        check_ollama: bool = Query(default=True),
    ) -> dict[str, Any]:
        scen = _validate_scenario_param(scenario)
        report = run_doctor_checks(
            scenario=scen,
            allow_remote=False,
            check_ollama=check_ollama and scen is None,
            probe_sudo=False,  # API GET never triggers sudo execution on the host
            cfg=cfg,
        )
        report["blocked_attempts_count"] = blocked_log.count()
        return redact_structure(report, extra_literals=_local_redaction_literals())

    @api.get("/tools")
    def list_tools() -> dict[str, Any]:
        registry = build_default_registry(blocked_log=blocked_log)
        return {
            "tools": [
                {
                    "name": t.name,
                    "description": t.description,
                    "cache_class": t.cache_class,
                    "enum_args": {k: list(v) for k, v in t.enum_args.items()},
                    "arg_descriptions": t.arg_descriptions,
                }
                for t in registry.definitions()
            ]
        }

    @api.get("/tools/{tool_name}")
    def inspect_tool(
        tool_name: str,
        scenario: str | None = Query(default=None),
        bus: str | None = Query(default=None),
    ) -> dict[str, Any]:
        """Run a single allow-listed inspection tool and return redacted preview, envelope, and derived fields."""
        scen = _validate_scenario_param(scenario)
        runner = build_runner(scenario=scen, cfg=cfg)
        runner.blocked_log = blocked_log
        registry = build_default_registry(blocked_log=blocked_log)

        args: dict[str, str] = {}
        if bus is not None:
            args["bus"] = bus

        try:
            # On real machine in web API, do NOT invoke sudo from GET /tools/get_memory
            # unless a fixture scenario is selected (avoids unexpected privileged calls over HTTP).
            if scen is None and tool_name == "get_memory":
                orig_run = runner.run_command

                def _no_sudo_run(command_id: str):
                    if command_id == "dmidecode_memory_sudo":
                        from hwassistant.safety.runner import CommandResult

                        return CommandResult(
                            command_id=command_id,
                            argv=COMMAND_REGISTRY[command_id].argv,
                            returncode=1,
                            stdout="",
                            stderr="Web UI tool inspector does not invoke sudo on the live host; use CLI or a fixture scenario.",
                            status="permission_denied",
                            source_label="live",
                        )
                    return orig_run(command_id)

                runner.run_command = _no_sudo_run  # type: ignore[method-assign]

            envelope = registry.dispatch(tool_name, args, runner)
        except ToolCallValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        literals = _local_redaction_literals()
        redacted_env = redact_structure(envelope.model_dump(), extra_literals=literals)
        derived = _extract_derived_fields(tool_name, redacted_env.get("data") or {})
        redacted_raw_preview = redact(
            json.dumps(redacted_env.get("data") or {}, indent=2, ensure_ascii=True),
            extra_literals=literals,
        )
        return {
            "mode": f"fixture:{scen}" if scen else "real",
            "tool": tool_name,
            "arguments": args,
            "redacted_raw_output": redacted_raw_preview,
            "envelope": redacted_env,
            "derived_fields": derived,
        }

    @api.get("/safety")
    def get_safety() -> dict[str, Any]:
        try:
            norm_host, is_remote = validate_ollama_host(cfg.llm.host, allow_remote=False)
            loopback_ok = not is_remote
            loopback_note = f"Loopback enforced ({norm_host})"
        except LoopbackGuardError as exc:
            loopback_ok = False
            loopback_note = str(exc)

        commands = [
            {
                "command_id": spec.command_id,
                "argv": list(spec.argv),
                "requires_sudo": spec.requires_sudo,
                "description": spec.description,
            }
            for spec in COMMAND_REGISTRY.values()
        ]
        sudo_commands = [c for c in commands if c["command_id"] in SUDO_COMMAND_IDS]

        return {
            "read_only_api": True,
            "shell_execution": False,
            "command_allowlist": commands,
            "sudo_allowlist": sudo_commands,
            "allowed_dmi_files": sorted(ALLOWED_DMI_FILES),
            "allowed_file_patterns": [p.pattern for p in ALLOWED_FILE_PATTERNS],
            "loopback_guard": {
                "enforced": loopback_ok,
                "ollama_host": cfg.llm.host,
                "api_bind_host": cfg.web.host,
                "host_header_allowlist": cfg.web.allowed_hosts,
                "wildcard_cors": False,
                "status": loopback_note,
            },
            "blocked_attempts": [e.model_dump() for e in blocked_log.entries()],
            "blocked_attempts_count": blocked_log.count(),
        }

    @api.post("/chat")
    def post_chat(req: ChatRequest) -> dict[str, Any]:
        scen = _validate_scenario_param(req.scenario)
        try:
            orch = _get_orchestrator(req.session_id, scen)
            if req.reset:
                orch.reset()
            result = orch.ask(req.question)
        except (LoopbackGuardError, OllamaUnavailableError) as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

        literals = _local_redaction_literals()
        return redact_structure(
            {
                "mode": f"fixture:{scen}" if scen else "real",
                "session_id": req.session_id,
                "question": result.question,
                "answer": result.answer,
                "tool_trace": [t.model_dump() for t in result.tool_trace],
                "verification": result.verification.model_dump(),
                "flags": result.flags.model_dump(),
                "unknown_reasons": result.unknown_reasons,
                "blocked_attempts": [b.model_dump() for b in result.blocked_attempts],
                "telemetry": result.telemetry.model_dump(),
            },
            extra_literals=literals,
        )

    @api.get("/eval/latest")
    def get_eval_latest() -> dict[str, Any]:
        path = resolved_data_dir / "eval_latest.json"
        if not path.is_file():
            return {
                "available": False,
                "status": "not_run_yet",
                "human_reviewed": False,
                "caveat": "in-sample, fixture-derived expectations, not human-reviewed",
            }
        data = json.loads(path.read_text(encoding="utf-8"))
        return {"available": True, **data}

    @api.get("/eval/heldout")
    def get_eval_heldout() -> dict[str, Any]:
        path = resolved_data_dir / "heldout_latest.json"
        if not path.is_file():
            return {
                "available": False,
                "status": "not_run_yet",
                "evaluation_type": "Held-out (not used for tuning)",
                "message": "Not run yet. Author 10+ questions with `make heldout` and run `make eval-heldout` once.",
            }
        data = json.loads(path.read_text(encoding="utf-8"))
        return {"available": True, **data}

    @api.get("/eval/archive")
    def get_eval_archive() -> dict[str, Any]:
        """Read-only access to eval_cases.yaml catalog counts and archived mixed-config Run 1."""
        cases_path = resolved_data_dir / "eval_cases.yaml"
        suite_catalog: dict[str, Any] = {"available": False}
        if cases_path.is_file():
            try:
                raw_yaml = yaml.safe_load(cases_path.read_text(encoding="utf-8"))
                cases = raw_yaml.get("cases") if isinstance(raw_yaml, dict) else []
                if isinstance(cases, list):
                    suite_catalog = {
                        "available": True,
                        "total_cases": len(cases),
                        "quick_cases": sum(1 for c in cases if c.get("quick")),
                        "by_category": dict(Counter(str(c.get("category", "unknown")) for c in cases)),
                        "by_scenario": dict(Counter(str(c.get("scenario", "unknown")) for c in cases)),
                    }
            except Exception:
                suite_catalog = {"available": False}

        mixed_path = resolved_data_dir / "eval_run1_mixed_config.json"
        mixed_run: dict[str, Any] = {"available": False}
        if mixed_path.is_file():
            try:
                raw_mixed = json.loads(mixed_path.read_text(encoding="utf-8"))
                mixed_run = {
                    "available": True,
                    "comparable_to_latest": False,
                    "comparison_warning": (
                        "Archived mixed-configuration run: Cases 1–9 ran without num_predict/repeat_penalty "
                        "and Cases 10–17 ran with num_predict=1024 and repeat_penalty=1.1 (before the "
                        "untagged truncated-thinking guard). Do NOT compare directly against the uniform run."
                    ),
                    "caveat": (
                        "in-sample, fixture-derived expectations, generation settings changed mid-run, "
                        "not human-reviewed"
                    ),
                    **{k: v for k, v in raw_mixed.items() if k != "caveat"},
                }
            except Exception:
                mixed_run = {"available": False}

        return {
            "suite_catalog": suite_catalog,
            "mixed_config_run": mixed_run,
        }

    return api


app = create_app()
