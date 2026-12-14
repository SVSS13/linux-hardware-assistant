import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { api } from "../api/client";
import type { ChatResponse } from "../api/types";
import { Badge } from "../components/Badge";
import { EmptyBox, ErrorBox } from "../components/StateBox";

const STARTER_PROMPTS = [
  "Can I add more RAM, and how much?",
  "Is my SSD NVMe?",
  "What GPU do I have?",
  "What is my battery health?",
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
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold text-slate-100">Hardware Q&amp;A Chat</h2>
          <p className="text-xs text-slate-400">
            Active target: <span className="font-mono text-sky-300">{scenario}</span> — local Ollama only, read-only tools.
          </p>
        </div>
        <button
          type="button"
          onClick={handleClear}
          className="rounded-md border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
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
            className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs text-slate-300 hover:border-sky-600 hover:text-sky-200 disabled:opacity-50"
          >
            {prompt}
          </button>
        ))}
      </div>

      {chatMutation.isError && (
        <ErrorBox message={chatMutation.error.message} />
      )}

      {history.length === 0 && !chatMutation.isPending ? (
        <EmptyBox
          title="No messages yet"
          detail="Ask a hardware question below or click a starter prompt above. Switch scenarios in the header to demo fixtures."
        />
      ) : (
        <div className="space-y-4">
          {history.map((turn, idx) => (
            <div
              key={`${turn.session_id}-${idx}`}
              className="rounded-lg border border-slate-800 bg-slate-900/70 p-4 space-y-3"
            >
              <div className="text-xs font-medium uppercase tracking-wide text-slate-400">
                You ({turn.mode})
              </div>
              <div className="text-sm font-medium text-slate-100">{turn.question}</div>

              <div className="border-t border-slate-800 pt-3 space-y-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-xs font-medium uppercase tracking-wide text-sky-400">
                    Assistant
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
                  {turn.flags.fallback_router_used && (
                    <Badge tone="amber">Keyword safety net</Badge>
                  )}
                  <span className="ml-auto font-mono text-xs text-slate-400">
                    {Math.round(turn.telemetry.latency_ms)} ms · prompt={turn.telemetry.max_prompt_eval_count} · eval={turn.telemetry.eval_count}
                  </span>
                </div>

                {turn.flags.answered_from_raw_facts && (
                  <div className="rounded border border-amber-700/60 bg-amber-950/40 px-3 py-2 text-xs text-amber-200">
                    {turn.flags.truncated_thinking
                      ? "The model exhausted its token budget while reasoning (truncated thinking), so this answer was generated deterministically from structured tool facts."
                      : "The model draft did not pass numeric/grounding verification, so this answer was generated deterministically from structured tool facts."}
                  </div>
                )}

                <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-100">
                  {turn.answer}
                </p>

                <details className="rounded-md border border-slate-800 bg-slate-950/60 p-2.5">
                  <summary className="cursor-pointer text-xs font-medium text-slate-300">
                    Tool trace ({turn.tool_trace.length} call{turn.tool_trace.length === 1 ? "" : "s"})
                    {turn.blocked_attempts.length > 0
                      ? ` · ${turn.blocked_attempts.length} blocked`
                      : ""}
                  </summary>
                  <div className="mt-2 space-y-2">
                    {turn.tool_trace.length === 0 ? (
                      <div className="text-xs text-slate-400">No system tools executed on this turn.</div>
                    ) : (
                      turn.tool_trace.map((tr, tIdx) => (
                        <div
                          key={`${tr.tool}-${tIdx}`}
                          className="rounded border border-slate-800 bg-slate-900 p-2 text-xs"
                        >
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono font-semibold text-sky-300">{tr.tool}</span>
                            <Badge tone={tr.status === "ok" ? "green" : "amber"}>
                              {tr.status}
                            </Badge>
                            {tr.cache_hit && <Badge tone="blue">cached</Badge>}
                            <span className="font-mono text-slate-400">
                              {tr.duration_ms.toFixed(1)} ms
                            </span>
                          </div>
                          <pre className="mt-2 max-h-56 overflow-auto rounded bg-slate-950 p-2 font-mono text-[11px] text-slate-300">
                            {JSON.stringify(tr.envelope, null, 2)}
                          </pre>
                        </div>
                      ))
                    )}
                  </div>
                </details>
              </div>
            </div>
          ))}

          {chatMutation.isPending && (
            <div className="rounded-lg border border-sky-800/60 bg-sky-950/30 p-4 text-sm text-sky-200">
              Running allow-listed tools and local Ollama inference...
            </div>
          )}
        </div>
      )}

      <form onSubmit={handleSubmit} className="flex gap-2">
        <input
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask about RAM, SSD/NVMe, GPU, CPU, battery, sensors, or follow up..."
          disabled={chatMutation.isPending}
          className="flex-1 rounded-md border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-sky-500 focus:outline-none disabled:opacity-60"
        />
        <button
          type="submit"
          disabled={chatMutation.isPending || !question.trim()}
          className="rounded-md bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-500 disabled:opacity-50"
        >
          {chatMutation.isPending ? "Thinking..." : "Send"}
        </button>
      </form>
    </div>
  );
}
