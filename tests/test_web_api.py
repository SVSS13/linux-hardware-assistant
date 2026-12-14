"""Tests for local-only FastAPI backend, DNS-rebinding/Origin security, and all 8 endpoints."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from hwassistant.config import load_config
from hwassistant.llm.base import LLMClient, LLMReply, ToolCallRequest
from hwassistant.web.api import create_app


class _StubWebLLM(LLMClient):
    def __init__(self, replies: list[LLMReply]) -> None:
        self._replies = list(replies)

    def chat(self, messages, tools=None) -> LLMReply:
        if not self._replies:
            return LLMReply(content="You have 16 GB RAM installed in 1 of 2 slots.")
        return self._replies.pop(0)


def _make_client(replies: list[LLMReply] | None = None, data_dir: Path | None = None) -> TestClient:
    stub = _StubWebLLM(replies or [])
    app = create_app(
        config=load_config(load_env_file=False),
        llm_factory=lambda: stub,
        data_dir=data_dir,
    )
    return TestClient(app, base_url="http://127.0.0.1:8765")


def test_host_header_blocks_dns_rebinding_and_allows_loopback() -> None:
    client = _make_client()

    ok = client.get("/health", headers={"Host": "127.0.0.1:8765"})
    assert ok.status_code == 200
    assert ok.headers["x-content-type-options"] == "nosniff"
    assert ok.headers["x-frame-options"] == "DENY"

    ok_local = client.get("/health", headers={"Host": "localhost:8765"})
    assert ok_local.status_code == 200

    for bad_host in ("evil.com", "127.0.0.1.evil.com", "192.168.1.5:8765", "example.org:80"):
        bad = client.get("/health", headers={"Host": bad_host})
        assert bad.status_code == 403, f"Expected 403 for Host={bad_host!r}"


def test_origin_check_and_no_wildcard_cors() -> None:
    client = _make_client()

    # Loopback origin allowed with echoed origin (never `*`)
    ok_opt = client.options(
        "/chat",
        headers={"Origin": "http://127.0.0.1:5173"},
    )
    assert ok_opt.status_code == 204
    assert ok_opt.headers.get("access-control-allow-origin") == "http://127.0.0.1:5173"
    assert ok_opt.headers.get("access-control-allow-origin") != "*"

    # Remote origin rejected on both GET and POST
    bad_get = client.get("/health", headers={"Origin": "https://evil.example"})
    assert bad_get.status_code == 403

    bad_post = client.post(
        "/chat",
        json={"question": "How much RAM?", "scenario": "laptop_2slots_1populated"},
        headers={"Origin": "https://evil.example"},
    )
    assert bad_post.status_code == 403

    bad_ref = client.post(
        "/chat",
        json={"question": "How much RAM?", "scenario": "laptop_2slots_1populated"},
        headers={"Referer": "https://evil.example/attack"},
    )
    assert bad_ref.status_code == 403


def test_scenarios_tools_inspector_and_blocked_attempt_logging() -> None:
    client = _make_client()

    scens = client.get("/scenarios")
    assert scens.status_code == 200
    ids = [s["id"] for s in scens.json()["scenarios"]]
    assert "real" in ids
    assert "laptop_2slots_1populated" in ids
    assert len(ids) == 12  # real + 11 fixtures

    tools = client.get("/tools")
    assert tools.status_code == 200
    assert len(tools.json()["tools"]) == 10

    # Inspect get_memory on fixture -> redacted, no serials, includes upgrade_analysis
    mem = client.get("/tools/get_memory", params={"scenario": "laptop_2slots_1populated"})
    assert mem.status_code == 200
    body = mem.json()
    assert body["envelope"]["status"] == "ok"
    assert body["derived_fields"]["upgrade_analysis"]["largest_stick_to_add_gb"] == 32.0
    assert "FAKE-SN-" not in body["redacted_raw_output"]

    # Inspect get_network on fixture -> no MAC addresses
    net = client.get("/tools/get_network", params={"scenario": "laptop_2slots_1populated"})
    assert net.status_code == 200
    assert "02:00:00:00:00:" not in net.text

    # Unknown tool rejected with 400 and recorded in GET /safety blocked_attempts
    bad = client.get("/tools/run_shell", params={"scenario": "laptop_2slots_1populated"})
    assert bad.status_code == 400

    safety = client.get("/safety")
    assert safety.status_code == 200
    sdata = safety.json()
    assert sdata["shell_execution"] is False
    assert sdata["loopback_guard"]["enforced"] is True
    assert sdata["loopback_guard"]["wildcard_cors"] is False
    assert len(sdata["sudo_allowlist"]) == 1
    assert sdata["blocked_attempts_count"] >= 1
    assert any(a["target"] == "run_shell" for a in sdata["blocked_attempts"])


def test_doctor_chat_and_eval_endpoints(tmp_path: Path) -> None:
    client = _make_client(
        replies=[
            LLMReply(tool_calls=[ToolCallRequest(name="get_memory", arguments={})]),
            LLMReply(
                content=(
                    "You have 16 GB in 1 of 2 slots (1 free). "
                    "Board max is 64 GB (low confidence), so you can add up to 32 GB."
                )
            ),
        ],
        data_dir=tmp_path,
    )

    doc = client.get("/doctor", params={"scenario": "permission_denied_dmidecode"})
    assert doc.status_code == 200
    assert doc.json()["root_data"]["status"] == "permission_denied"

    chat = client.post(
        "/chat",
        json={
            "question": "Can I add more RAM?",
            "scenario": "laptop_2slots_1populated",
            "session_id": "s1",
        },
        headers={"Origin": "http://127.0.0.1:5173"},
    )
    assert chat.status_code == 200
    cdata = chat.json()
    assert cdata["verification"]["passed"] is True
    assert cdata["flags"]["answered_from_raw_facts"] is False
    assert [t["tool"] for t in cdata["tool_trace"]] == ["get_memory"]

    # Held-out & eval endpoints return clean "not_run_yet" empty state when files absent
    ev = client.get("/eval/latest")
    assert ev.status_code == 200
    assert ev.json()["available"] is False

    ho = client.get("/eval/heldout")
    assert ho.status_code == 200
    assert ho.json()["available"] is False
    assert ho.json()["status"] == "not_run_yet"
    assert "Held-out" in ho.json()["evaluation_type"]


def test_api_is_strictly_read_only_except_post_chat_and_serves_real_eval_latest() -> None:
    app = create_app(config=load_config(load_env_file=False))
    allowed_methods_by_path: dict[str, set[str]] = {}
    for route in app.routes:
        path = getattr(route, "path", None)
        methods = getattr(route, "methods", None)
        if path and methods:
            allowed_methods_by_path[path] = set(methods) - {"HEAD", "OPTIONS"}

    # No route accepts PUT, DELETE, or PATCH; only /chat accepts POST
    for path, methods in allowed_methods_by_path.items():
        assert not (methods & {"PUT", "DELETE", "PATCH"}), f"Mutating method on {path}: {methods}"
        if "POST" in methods:
            assert path == "/chat", f"Unexpected POST endpoint: {path}"
        else:
            assert methods == {"GET"}, f"Expected GET-only route on {path}: {methods}"

    # Verify /eval/latest serves the real data/eval_latest.json with caveat and human_reviewed=False
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    ev = client.get("/eval/latest")
    assert ev.status_code == 200
    body = ev.json()
    assert body["available"] is True
    assert body["human_reviewed"] is False
    assert "in-sample" in body["caveat"].lower()

    # Verify /eval/archive serves suite catalog + non-comparable mixed-config archive read-only
    arch = client.get("/eval/archive")
    assert arch.status_code == 200
    adata = arch.json()
    assert adata["suite_catalog"]["available"] is True
    assert adata["suite_catalog"]["total_cases"] >= 50
    assert adata["mixed_config_run"]["available"] is True
    assert adata["mixed_config_run"]["comparable_to_latest"] is False
    assert "changed mid-run" in adata["mixed_config_run"]["caveat"]
