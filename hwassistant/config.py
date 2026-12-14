"""Typed configuration loader for linux-hardware-assistant."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"


class LLMConfig(BaseModel):
    host: str = "http://127.0.0.1:11434"
    model: str = "qwen3:4b"
    fallback_model: str = "qwen3:8b"
    temperature: float = 0.0
    num_ctx: int = 4096
    num_predict: int = 1024
    repeat_penalty: float = 1.1
    keep_alive: str = "10m"
    think: bool = False
    request_timeout_seconds: float = 120.0
    readiness_retries: int = 5
    readiness_backoff_seconds: float = 0.5


class SafetyConfig(BaseModel):
    command_timeout_seconds: float = 5.0
    max_output_bytes: int = 262144
    max_field_length: int = 512
    blocked_log_max_entries: int = 200


class OrchestratorConfig(BaseModel):
    max_iterations: int = 4
    prompt_version: str = "system_v1"


class CacheConfig(BaseModel):
    static_ttl_seconds: int = 3600
    dynamic_ttl_seconds: int = 15


class VerifierConfig(BaseModel):
    numeric_rel_tolerance: float = 0.05
    numeric_abs_tolerance: float = 0.5
    max_regenerations: int = 1


class WebConfig(BaseModel):
    host: str = "127.0.0.1"
    port: int = 8765
    allowed_hosts: list[str] = Field(default_factory=lambda: ["127.0.0.1", "localhost"])


class AppConfig(BaseModel):
    llm: LLMConfig = Field(default_factory=LLMConfig)
    safety: SafetyConfig = Field(default_factory=SafetyConfig)
    orchestrator: OrchestratorConfig = Field(default_factory=OrchestratorConfig)
    cache: CacheConfig = Field(default_factory=CacheConfig)
    verifier: VerifierConfig = Field(default_factory=VerifierConfig)
    web: WebConfig = Field(default_factory=WebConfig)


def load_config(
    config_path: Path | None = None,
    *,
    load_env_file: bool = True,
) -> AppConfig:
    """Load config from config.yaml and apply allowed environment variable overrides."""
    if load_env_file:
        env_file = PROJECT_ROOT / ".env"
        if env_file.is_file():
            load_dotenv(env_file, override=False)

    path = config_path or DEFAULT_CONFIG_PATH
    raw: dict[str, Any] = {}
    if path.is_file():
        with path.open("r", encoding="utf-8") as fh:
            loaded = yaml.safe_load(fh)
            if isinstance(loaded, dict):
                raw = loaded

    cfg = AppConfig.model_validate(raw)

    if env_host := os.environ.get("OLLAMA_HOST"):
        cfg.llm.host = env_host
    if env_model := os.environ.get("OLLAMA_MODEL"):
        cfg.llm.model = env_model
    if env_fallback := os.environ.get("OLLAMA_FALLBACK_MODEL"):
        cfg.llm.fallback_model = env_fallback
    if env_port := os.environ.get("HWA_WEB_PORT"):
        cfg.web.port = int(env_port)

    return cfg
