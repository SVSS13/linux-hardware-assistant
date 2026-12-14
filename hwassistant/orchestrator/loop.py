"""Main orchestrator loop: tool dispatch, guards, cache, verification, and streaming."""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from hwassistant.config import AppConfig, PROJECT_ROOT, load_config
from hwassistant.llm.base import LLMClient, LLMReply, strip_thinking_text
from hwassistant.orchestrator.cache import ToolResultCache
from hwassistant.orchestrator.guards import (
    CORRECTIVE_SKIPPED_TOOL_MSG,
    enforce_context_budget,
    has_thinking_leak,
    wrap_compact_tool_output,
)
from hwassistant.orchestrator.router_fallback import (
    build_out_of_scope_reply,
    build_read_only_refusal,
    decompose_multipart_tools,
    infer_tools_from_keywords,
    is_clearly_out_of_scope,
    is_write_request,
    looks_like_hardware_question,
)
from hwassistant.orchestrator.verifier import (
    VerificationResult,
    render_raw_facts_fallback,
    verify_answer_grounding,
)
from hwassistant.safety.allowlist import BlockedAttempt, ToolCallValidationError
from hwassistant.safety.runner import CommandRunner
from hwassistant.tools import ToolRegistry, build_default_registry
from hwassistant.tools.base import ToolEnvelope

PROMPTS_DIR = PROJECT_ROOT / "hwassistant" / "llm" / "prompts"


class ToolTraceEntry(BaseModel):
    """Per-tool execution record for CLI/UI inspection and evaluation."""

    tool: str
    arguments: dict[str, str] = Field(default_factory=dict)
    cache_hit: bool = False
    status: str
    duration_ms: float = 0.0
    envelope: ToolEnvelope


class TurnTelemetry(BaseModel):
    """Measured latency and token statistics for a single turn."""

    latency_ms: float = 0.0
    llm_turns: int = 0
    prompt_eval_count: int = 0
    eval_count: int = 0
    estimated_prompt_tokens: int = 0
    max_prompt_eval_count: int = 0
    context_compacted: bool = False


class TurnFlags(BaseModel):
    """Safety, guard, and fallback telemetry flags for a turn."""

    skipped_tool_retry_used: bool = False
    fallback_router_used: bool = False
    answered_from_raw_facts: bool = False
    truncated_thinking: bool = False
    regen_timeout: bool = False
    read_only_refusal: bool = False
    out_of_scope: bool = False
    thinking_stripped: bool = False
    context_compacted: bool = False


class TurnResult(BaseModel):
    """Complete result returned by Orchestrator.ask()."""

    question: str
    answer: str
    tool_trace: list[ToolTraceEntry] = Field(default_factory=list)
    blocked_attempts: list[BlockedAttempt] = Field(default_factory=list)
    verification: VerificationResult = Field(
        default_factory=lambda: VerificationResult(passed=True)
    )
    flags: TurnFlags = Field(default_factory=TurnFlags)
    unknown_reasons: list[str] = Field(default_factory=list)
    prompt_messages: list[dict[str, Any]] = Field(default_factory=list)
    telemetry: TurnTelemetry = Field(default_factory=TurnTelemetry)


StatusCallback = Callable[[str], None]
TokenCallback = Callable[[str], None]


class Orchestrator:
    """Drives the bounded tool-calling loop with safety, verification, and caching."""

    def __init__(
        self,
        *,
        llm: LLMClient,
        runner: CommandRunner,
        registry: ToolRegistry | None = None,
        config: AppConfig | None = None,
        system_prompt: str | None = None,
    ) -> None:
        self.cfg = config or load_config()
        self.llm = llm
        self.runner = runner
        self.registry = registry or build_default_registry(blocked_log=runner.blocked_log)
        self.cache = ToolResultCache(
            static_ttl_seconds=self.cfg.cache.static_ttl_seconds,
            dynamic_ttl_seconds=self.cfg.cache.dynamic_ttl_seconds,
        )
        prompt_path = PROMPTS_DIR / f"{self.cfg.orchestrator.prompt_version}.md"
        self.system_prompt = (
            system_prompt
            if system_prompt is not None
            else prompt_path.read_text(encoding="utf-8")
        )
        self.history: list[dict[str, Any]] = []

    def reset(self) -> None:
        self.history.clear()
        self.cache.clear()

    def _execute_tool(
        self,
        tool_name: Any,
        arguments: Any,
        *,
        on_status: StatusCallback | None = None,
    ) -> tuple[ToolEnvelope | None, ToolTraceEntry | None, str | None]:
        """Validate, check cache, or run tool. Returns (envelope, trace, error_message)."""
        try:
            validated_name, validated_args = self.registry._validator.validate(
                tool_name, arguments
            )
        except ToolCallValidationError as exc:
            return None, None, str(exc)

        cached = self.cache.get(validated_name, validated_args)
        if cached is not None:
            trace = ToolTraceEntry(
                tool=validated_name,
                arguments=validated_args,
                cache_hit=True,
                status=cached.status,
                duration_ms=0.0,
                envelope=cached,
            )
            return cached, trace, None

        if on_status is not None:
            on_status(f"Running {validated_name}...")

        t0 = time.monotonic()
        envelope = self.registry.dispatch(validated_name, validated_args, self.runner)
        dt_ms = round((time.monotonic() - t0) * 1000.0, 2)

        tool_def = self.registry.get(validated_name)
        cache_class = tool_def.cache_class if tool_def else "static"
        self.cache.put(validated_name, validated_args, envelope, cache_class=cache_class)

        trace = ToolTraceEntry(
            tool=validated_name,
            arguments=validated_args,
            cache_hit=False,
            status=envelope.status,
            duration_ms=dt_ms,
            envelope=envelope,
        )
        return envelope, trace, None

    def _call_llm(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None,
        telemetry: TurnTelemetry,
        flags: TurnFlags,
        stream: bool = False,
        on_token: TokenCallback | None = None,
    ) -> tuple[LLMReply, list[dict[str, Any]]]:
        bounded_msgs, est_tokens, compacted = enforce_context_budget(
            messages,
            tools,
            num_ctx=self.cfg.llm.num_ctx,
            margin_tokens=1024,
        )
        telemetry.estimated_prompt_tokens = max(telemetry.estimated_prompt_tokens, est_tokens)
        if compacted:
            telemetry.context_compacted = True
            flags.context_compacted = True

        if stream and on_token is not None:
            reply = self.llm.chat_stream(bounded_msgs, tools=tools, on_token=on_token)
        else:
            reply = self.llm.chat(bounded_msgs, tools=tools)

        telemetry.llm_turns += 1
        telemetry.prompt_eval_count += reply.prompt_eval_count
        telemetry.eval_count += reply.eval_count
        telemetry.max_prompt_eval_count = max(
            telemetry.max_prompt_eval_count, reply.prompt_eval_count
        )
        if reply.thinking or (reply.raw_content and reply.raw_content != reply.content):
            flags.thinking_stripped = True
        if reply.truncated_thinking:
            flags.truncated_thinking = True
        return reply, bounded_msgs

    def ask(
        self,
        question: str,
        *,
        on_status: StatusCallback | None = None,
        on_token: TokenCallback | None = None,
        stream: bool = False,
    ) -> TurnResult:
        """Process one user turn with full safety, tool calling, and verification."""
        turn_start = time.monotonic()
        blocked_before = self.registry.blocked_log.count()
        flags = TurnFlags()
        telemetry = TurnTelemetry()
        tool_trace: list[ToolTraceEntry] = []
        turn_envelopes: list[ToolEnvelope] = []

        # 1. Deterministic read-only refusal before touching LLM or tools.
        if is_write_request(question):
            refusal = build_read_only_refusal(question)
            flags.read_only_refusal = True
            if stream and on_token is not None:
                on_token(refusal)
            telemetry.latency_ms = round((time.monotonic() - turn_start) * 1000.0, 1)
            return TurnResult(
                question=question,
                answer=refusal,
                flags=flags,
                unknown_reasons=["read_only_refusal"],
                telemetry=telemetry,
            )

        # 2. Deterministic out-of-scope refusal for clearly unrelated questions.
        if is_clearly_out_of_scope(question):
            reply_text = build_out_of_scope_reply()
            flags.out_of_scope = True
            if stream and on_token is not None:
                on_token(reply_text)
            telemetry.latency_ms = round((time.monotonic() - turn_start) * 1000.0, 1)
            return TurnResult(
                question=question,
                answer=reply_text,
                flags=flags,
                unknown_reasons=["out_of_scope"],
                telemetry=telemetry,
            )

        tools_schema = self.registry.ollama_tools()
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": self.system_prompt},
            *self.history,
            {"role": "user", "content": question},
        ]
        last_sent_messages = messages

        if on_status is not None:
            on_status("Selecting hardware inspection tools...")

        max_iter = self.cfg.orchestrator.max_iterations
        draft_answer = ""
        skipped_retried = False
        streamed_answer_emitted = False
        called_this_turn: set[str] = set()
        force_no_tools = False

        for _iteration in range(max_iter):
            # Keep tools available for multi-tool chaining, unless a duplicate call forced synthesis.
            can_stream_now = stream and bool(turn_envelopes) and on_token is not None
            active_tools = None if force_no_tools else tools_schema
            reply, last_sent_messages = self._call_llm(
                messages,
                tools=active_tools,
                telemetry=telemetry,
                flags=flags,
                stream=can_stream_now,
                on_token=on_token if can_stream_now else None,
            )
            if can_stream_now and not reply.tool_calls and reply.content:
                streamed_answer_emitted = True

            if reply.tool_calls:
                # Detect redundant repeat tool calls in the same turn and force final synthesis.
                deduped_calls = []
                for tc in reply.tool_calls:
                    key = f"{tc.name}:{sorted(tc.arguments.items())}"
                    if key not in called_this_turn:
                        deduped_calls.append((tc, key))
                if not deduped_calls:
                    force_no_tools = True
                    if on_status is not None:
                        on_status("Synthesizing grounded answer from collected facts...")
                    continue

                # Append assistant message requesting only the new (non-duplicate) tool calls.
                messages.append(
                    {
                        "role": "assistant",
                        "content": "",
                        "tool_calls": [
                            {
                                "function": {
                                    "name": tc.name,
                                    "arguments": tc.arguments,
                                }
                            }
                            for tc, _ in deduped_calls
                        ],
                    }
                )
                for tc, key in deduped_calls:
                    called_this_turn.add(key)
                    env, trace, err = self._execute_tool(
                        tc.name, tc.arguments, on_status=on_status
                    )
                    if err is not None:
                        messages.append(
                            {
                                "role": "tool",
                                "name": str(tc.name),
                                "content": f"BLOCKED TOOL CALL: {err}. Use only registered tools and valid enum values.",
                            }
                        )
                        continue
                    assert env is not None and trace is not None
                    tool_trace.append(trace)
                    turn_envelopes.append(env)
                    messages.append(
                        {
                            "role": "tool",
                            "name": env.tool,
                            "content": wrap_compact_tool_output(env),
                        }
                    )
                if on_status is not None:
                    on_status("Synthesizing grounded answer...")
                continue

            # Model produced text without calling any tool.
            candidate = strip_thinking_text(reply.content)

            # Check for complete skipped-tool OR partial multi-part tool omission
            # (e.g. "1. OS? 2. GPUs? 3. RAM?" where model called only get_system_overview).
            called_tool_names = {e.tool for e in turn_envelopes}
            missing_multipart: list[tuple[str, dict[str, str]]] = []
            if turn_envelopes:
                expected_multipart = decompose_multipart_tools(question)
                missing_multipart = [
                    (t, a) for (t, a) in expected_multipart if t not in called_tool_names
                ]

            needs_tool_guard = (
                not turn_envelopes
                and looks_like_hardware_question(
                    question, last_tools_used=self.cache.last_tools_used
                )
            ) or bool(missing_multipart)

            if needs_tool_guard:
                if not skipped_retried:
                    skipped_retried = True
                    flags.skipped_tool_retry_used = True
                    if missing_multipart:
                        missing_names = ", ".join(t for t, _ in missing_multipart)
                        if on_status is not None:
                            on_status(f"Missing tools for multi-part question ({missing_names}); retrying...")
                        retry_prompt = (
                            f"Your question has multiple parts and you have not called: {missing_names}. "
                            "Call those tool(s) now so every part of the question is answered from tool output."
                        )
                    else:
                        if on_status is not None:
                            on_status("Model skipped tools; retrying with tool reminder...")
                        retry_prompt = CORRECTIVE_SKIPPED_TOOL_MSG
                    messages.append({"role": "assistant", "content": candidate})
                    messages.append({"role": "user", "content": retry_prompt})
                    force_no_tools = False
                    continue

                # Retry still omitted required tool(s) -> invoke keyword-to-tool safety net!
                inferred = (
                    missing_multipart
                    if missing_multipart
                    else infer_tools_from_keywords(
                        question, last_tools_used=self.cache.last_tools_used
                    )
                )
                if inferred:
                    flags.fallback_router_used = True
                    if on_status is not None:
                        on_status("Using keyword safety-net router to gather remaining hardware facts...")
                    for tool_name, t_args in inferred:
                        if tool_name in called_tool_names:
                            continue
                        env, trace, err = self._execute_tool(
                            tool_name, t_args, on_status=on_status
                        )
                        if err is None and env is not None and trace is not None:
                            tool_trace.append(trace)
                            turn_envelopes.append(env)
                            called_tool_names.add(env.tool)
                            messages.append(
                                {
                                    "role": "tool",
                                    "name": env.tool,
                                    "content": wrap_compact_tool_output(env),
                                }
                            )
                    # Ask LLM once more with all gathered tool facts.
                    final_reply, last_sent_messages = self._call_llm(
                        messages,
                        tools=None,
                        telemetry=telemetry,
                        flags=flags,
                        stream=stream and on_token is not None,
                        on_token=on_token if stream else None,
                    )
                    if stream and on_token is not None:
                        streamed_answer_emitted = True
                    draft_answer = strip_thinking_text(final_reply.content)
                    break

            draft_answer = candidate
            break
        else:
            # Reached max_iterations while still emitting tool_calls -> ask for final text answer.
            if turn_envelopes:
                final_reply, last_sent_messages = self._call_llm(
                    messages,
                    tools=None,
                    telemetry=telemetry,
                    flags=flags,
                    stream=stream and on_token is not None,
                    on_token=on_token if stream else None,
                )
                if stream and on_token is not None:
                    streamed_answer_emitted = True
                draft_answer = strip_thinking_text(final_reply.content)

        # Collect envelopes for verification (current turn, or cached recent envelopes on follow-up).
        verify_envelopes = turn_envelopes or self.cache.recent_envelopes()

        # Grounding verification + 1 regeneration + deterministic raw-facts fallback.
        if on_status is not None:
            on_status("Verifying numbers against hardware facts...")

        final_answer = strip_thinking_text(draft_answer)
        verification = verify_answer_grounding(
            final_answer,
            verify_envelopes,
            rel_tol=self.cfg.verifier.numeric_rel_tolerance,
            abs_tol=self.cfg.verifier.numeric_abs_tolerance,
        )

        if not verification.passed or not final_answer or has_thinking_leak(final_answer):
            if verify_envelopes and self.cfg.verifier.max_regenerations > 0:
                raw_facts = render_raw_facts_fallback(verify_envelopes)
                mismatch_reason = (
                    ["empty_draft_truncated_thinking"]
                    if (not final_answer and flags.truncated_thinking)
                    else verification.mismatches
                )
                regen_msgs = [
                    {"role": "system", "content": self.system_prompt},
                    {
                        "role": "user",
                        "content": (
                            f"Question: {question}\n"
                            f"Your previous draft had grounding mismatches: {mismatch_reason}.\n"
                            f"Write a short, direct answer (no preamble) covering all requested parts using ONLY these verified facts:\n{raw_facts}\n/no_think"
                        ),
                    },
                ]
                try:
                    regen_reply, last_sent_messages = self._call_llm(
                        regen_msgs,
                        tools=None,
                        telemetry=telemetry,
                        flags=flags,
                        stream=False,
                    )
                    regen_answer = strip_thinking_text(regen_reply.content)
                except Exception:
                    flags.regen_timeout = True
                    regen_answer = ""
                regen_check = verify_answer_grounding(
                    regen_answer,
                    verify_envelopes,
                    rel_tol=self.cfg.verifier.numeric_rel_tolerance,
                    abs_tol=self.cfg.verifier.numeric_abs_tolerance,
                )
                if regen_check.passed and regen_answer and not has_thinking_leak(regen_answer):
                    final_answer = regen_answer
                    verification = VerificationResult(
                        passed=True,
                        claims_checked=regen_check.claims_checked,
                        mismatches=[],
                        regenerated=True,
                        answered_from_raw_facts=False,
                    )
                else:
                    final_answer = raw_facts
                    flags.answered_from_raw_facts = True
                    verification = VerificationResult(
                        passed=False,
                        claims_checked=regen_check.claims_checked,
                        mismatches=regen_check.mismatches,
                        regenerated=True,
                        answered_from_raw_facts=True,
                    )
            elif verify_envelopes:
                final_answer = render_raw_facts_fallback(verify_envelopes)
                flags.answered_from_raw_facts = True
                verification.answered_from_raw_facts = True

        # Ensure streamed callers see the final text if it wasn't streamed earlier.
        if stream and on_token is not None and not streamed_answer_emitted:
            on_token(final_answer)

        # Update session history and last_tools_used for follow-ups.
        self.history.append({"role": "user", "content": question})
        self.history.append({"role": "assistant", "content": final_answer})
        if len(self.history) > 12:
            self.history = self.history[-12:]
        if turn_envelopes:
            self.cache.last_tools_used = [e.tool for e in turn_envelopes]

        unknown_reasons: list[str] = []
        for env in turn_envelopes:
            for reason in env.unknown_reasons:
                if reason not in unknown_reasons:
                    unknown_reasons.append(reason)

        new_blocked = self.registry.blocked_log.entries()[blocked_before:]
        telemetry.latency_ms = round((time.monotonic() - turn_start) * 1000.0, 1)

        return TurnResult(
            question=question,
            answer=final_answer,
            tool_trace=tool_trace,
            blocked_attempts=new_blocked,
            verification=verification,
            flags=flags,
            unknown_reasons=unknown_reasons,
            prompt_messages=last_sent_messages,
            telemetry=telemetry,
        )
