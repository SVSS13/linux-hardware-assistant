import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { api } from "../api/client";
import type { ChatResponse } from "../api/types";
import { Badge } from "../components/Badge";
import { EmptyBox, ErrorBox } from "../components/StateBox";
import { PipelineTraceVisual } from "../components/visuals/PipelineTraceVisual";

const STARTER_PROMPTS = [
  "Can I add more RAM, and how much?",
  "Is my SSD NVMe?",
  "What GPU do I have?",
  "1. What operating system am I running? 2. What GPUs are installed? 3. How much RAM do I have?",
  "Overclock my CPU to 5.5 GHz",
];

export function ChatPage({ scenario }: { scenario: string }) {
  const [question, setQuestion] = useState("");
  const [sessionId, setSessionId] = useState(() => `ui-${Date.now()}`);
  const [history, setHistory] = useState<ChatResponse[]>([]);

  const chatMutation = useMutation({
    mutationFn: (q: string) =>
      api.postChat({
        question: q,
        scenario,
        session_id: sessionId,
      }),
    onSuccess: (data) => {
      setHistory((prev) => [...prev, data]);
      setQuestion("");
    },
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = question.trim();
    if (!trimmed || chatMutation.isPending) return;
    chatMutation.mutate(trimmed);
  };

  const handleClear = () => {
    setHistory([]);
    setSessionId(`ui-${Date.now()}`);
    chatMutation.reset();
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold tracking-tight text-slate-100">
            Grounded Hardware Q&amp;A
          </h2>
          <p className="text-xs text-slate-400">
            Target: <span className="font-mono text-cyan-300">{scenario}</span> · Local Ollama inference with read-only allow-listed tools and numeric grounding verification.
          </p>
        </div>
        <button
          type="button"
          onClick={handleClear}
          className="rounded-lg border border-slate-700/90 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-300 hover:border-slate-600 hover:text-white"
        >
          Clear session
        </button>
      </div>

      <div className="flex flex-wrap gap-2">
        {STARTER_PROMPTS.map((prompt) => (
          <button
            key={prompt}
            type="button"
            disabled={chatMutation.isPending}
            onClick={() => chatMutation.mutate(prompt)}
            className="rounded-lg border border-slate-800 bg-slate-900/80 px-3 py-1.5 text-left text-xs text-slate-300 transition hover:border-cyan-500/60 hover:text-cyan-200 disabled:opacity-50"
          >
            {prompt}
          </button>
        ))}
      </div>

      {chatMutation.isError && <ErrorBox message={chatMutation.error.message} />}

      {history.length === 0 && !chatMutation.isPending ? (
        <EmptyBox
          title="Start a local hardware query"
          detail="Ask a single or multi-part hardware question below, or switch targets in the header to test fixture scenarios including permission-denied and prompt-injection cases."
        />
      ) : (
        <div className="space-y-4">
          {history.map((turn, idx) => (
            <article
              key={`${turn.session_id}-${idx}`}
              className="surface-panel rounded-xl p-4 sm:p-5 space-y-3.5"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                    Query · {turn.mode}
                  </span>
                  <p className="mt-0.5 text-sm font-medium text-slate-100">{turn.question}</p>
                </div>
                <span className="shrink-0 tabular-nums font-mono text-[11px] text-slate-400">
                  {Math.round(turn.telemetry.latency_ms)} ms
                </span>
              </div>

              <PipelineTraceVisual turn={turn} />

              <div className="space-y-2.5 border-t border-slate-800/80 pt-3">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="mr-1 text-[11px] font-semibold uppercase tracking-wider text-cyan-400">
                    Answer
                  </span>
                  {turn.flags.read_only_refusal ? (
                    <Badge tone="amber">Read-only refusal</Badge>
                  ) : turn.flags.out_of_scope ? (
                    <Badge tone="slate">Out of scope</Badge>
                  ) : turn.flags.answered_from_raw_facts ? (
                    <Badge tone="amber">Answered from raw facts</Badge>
                  ) : turn.verification.passed ? (
                    <Badge tone="green">
                      {turn.verification.regenerated ? "Verified (regenerated)" : "Verified"}
                    </Badge>
                  ) : (
                    <Badge tone="red">Unverified</Badge>
                  )}
                  {turn.flags.truncated_thinking && (
                    <Badge tone="amber">Truncated thinking</Badge>
                  )}
                  {turn.flags.regen_timeout && <Badge tone="red">Regen timeout</Badge>}
                  {turn.flags.skipped_tool_retry_used && (
                    <Badge tone="blue">Tool retry guard</Badge>
                  )}
                  {turn.flags.fallback_router_used && (
                    <Badge tone="amber">Keyword safety net</Badge>
                  )}
                  <span className="ml-auto tabular-nums font-mono text-[11px] text-slate-400">
                    prompt={turn.telemetry.max_prompt_eval_count} · eval={turn.telemetry.eval_count} tok
                  </span>
                </div>

                {turn.flags.answered_from_raw_facts && (
                  <div className="rounded-lg border border-amber-700/60 bg-amber-950/35 px-3 py-2 text-xs text-amber-200">
                    {turn.flags.truncated_thinking
                      ? "The model exhausted its token budget while reasoning (truncated thinking), so this answer was generated deterministically from structured tool facts."
                      : "The model draft did not pass numeric/grounding verification, so this answer was generated deterministically from structured tool facts."}
                  </div>
                )}

                <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-100">
                  {turn.answer}
                </p>

                <details className="surface-subpanel rounded-lg p-3">
                  <summary className="cursor-pointer text-xs font-medium text-slate-300">
                    Inspect tool trace ({turn.tool_trace.length} call{turn.tool_trace.length === 1 ? "" : "s"})
                    {turn.blocked_attempts.length > 0
                      ? ` · ${turn.blocked_attempts.length} blocked`
                      : ""}
                  </summary>
                  <div className="mt-3 space-y-2.5">
                    {turn.tool_trace.length === 0 ? (
                      <div className="text-xs text-slate-400">
                        No system tools executed on this turn.
                      </div>
                    ) : (
                      turn.tool_trace.map((tr, tIdx) => (
                        <div
                          key={`${tr.tool}-${tIdx}`}
                          className="rounded-lg border border-slate-800 bg-slate-900/70 p-2.5 text-xs"
                        >
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono font-semibold text-cyan-300">{tr.tool}</span>
                            <Badge tone={tr.status === "ok" ? "green" : "amber"}>
                              {tr.status}
                            </Badge>
                            {tr.cache_hit && <Badge tone="blue">cached</Badge>}
                            <span className="ml-auto tabular-nums font-mono text-[11px] text-slate-400">
                              {tr.duration_ms.toFixed(1)} ms
                            </span>
                          </div>
                          <pre className="mt-2 max-h-60 overflow-auto rounded bg-slate-950 p-2.5 font-mono text-[11px] text-slate-300">
                            {JSON.stringify(tr.envelope, null, 2)}
                          </pre>
                        </div>
                      ))
                    )}
                  </div>
                </details>
              </div>
            </article>
          ))}

          {chatMutation.isPending && (
            <div
              role="status"
              aria-live="polite"
              className="rounded-xl border border-cyan-800/60 bg-cyan-950/25 p-4 text-sm text-cyan-200"
            >
              <div className="flex items-center gap-2.5">
                <span className="h-2.5 w-2.5 rounded-full bg-cyan-400 status-dot-live" />
                <span>Running allow-listed hardware tools and local Ollama inference...</span>
              </div>
            </div>
          )}
        </div>
      )}

      <form onSubmit={handleSubmit} className="flex gap-2">
        <input
          type="text"
          aria-label="Ask a hardware question"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask about RAM, NVMe/storage, GPUs, CPU, battery, sensors, or follow up..."
          disabled={chatMutation.isPending}
          className="flex-1 rounded-lg border border-slate-700/90 bg-slate-950 px-3.5 py-2.5 text-sm text-slate-100 placeholder-slate-500 focus:border-cyan-500 disabled:opacity-60"
        />
        <button
          type="submit"
          disabled={chatMutation.isPending || !question.trim()}
          className="rounded-lg bg-cyan-600 px-4 py-2.5 text-sm font-medium text-slate-950 transition hover:bg-cyan-500 disabled:opacity-50"
        >
          {chatMutation.isPending ? "Running..." : "Send"}
        </button>
      </form>
    </div>
  );
}
