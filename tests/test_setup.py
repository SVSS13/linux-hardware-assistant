"""Baseline setup, configuration, and hygiene tests."""

from __future__ import annotations

import configparser
from pathlib import Path

from hwassistant.config import PROJECT_ROOT, load_config


def test_config_yaml_loads_with_expected_defaults() -> None:
    cfg = load_config(load_env_file=False)
    assert cfg.llm.temperature == 0.0
    assert cfg.safety.command_timeout_seconds == 5.0
    assert cfg.safety.max_output_bytes == 262144
    assert cfg.orchestrator.max_iterations == 4
    assert cfg.web.host == "127.0.0.1"


def test_env_example_contains_only_allowed_non_secret_keys() -> None:
    env_example = PROJECT_ROOT / ".env.example"
    assert env_example.is_file()
    keys = []
    for line in env_example.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        key, _, _ = stripped.partition("=")
        keys.append(key.strip())
    assert keys == [
        "OLLAMA_HOST",
        "OLLAMA_MODEL",
        "OLLAMA_FALLBACK_MODEL",
        "HWA_WEB_PORT",
    ]


def test_pytest_ini_defines_live_marker_and_skips_by_default() -> None:
    ini_path = PROJECT_ROOT / "pytest.ini"
    parser = configparser.ConfigParser()
    parser.read(ini_path, encoding="utf-8")
    assert "pytest" in parser
    assert "live:" in parser["pytest"]["markers"]
    assert "not live" in parser["pytest"]["addopts"]


def test_config_env_overrides(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:11435")
    monkeypatch.setenv("OLLAMA_MODEL", "qwen3:4b")
    monkeypatch.setenv("OLLAMA_FALLBACK_MODEL", "qwen3:8b")
    monkeypatch.setenv("HWA_WEB_PORT", "9001")
    cfg = load_config(config_path=tmp_path / "missing.yaml", load_env_file=False)
    assert cfg.llm.host == "http://127.0.0.1:11435"
    assert cfg.llm.model == "qwen3:4b"
    assert cfg.llm.fallback_model == "qwen3:8b"
    assert cfg.web.port == 9001
