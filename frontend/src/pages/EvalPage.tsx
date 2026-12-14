import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { Badge } from "../components/Badge";
import { EmptyBox, ErrorBox, LoadingBox } from "../components/StateBox";

export function EvalPage() {
  const latestQuery = useQuery({
    queryKey: ["eval-latest"],
    queryFn: api.getEvalLatest,
  });

  const heldoutQuery = useQuery({
    queryKey: ["eval-heldout"],
    queryFn: api.getEvalHeldout,
  });

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-lg font-semibold text-slate-100">Evaluation Metrics</h2>
        <p className="text-xs text-slate-400">
          Fixture-derived regression benchmarks separated strictly from human-authored held-out results.
        </p>
      </div>

      {/* Held-out card (human-only, frozen real machine) */}
      <section className="rounded-lg border border-sky-800/70 bg-sky-950/20 p-4 space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-sky-200">
            Held-out (not used for tuning)
          </h3>
          {heldoutQuery.data?.available ? (
            <Badge tone="green">Frozen run recorded</Badge>
          ) : (
            <Badge tone="amber">Not run yet</Badge>
          )}
        </div>

        {heldoutQuery.isLoading && <LoadingBox label="Checking held-out results..." />}
        {heldoutQuery.isError && <ErrorBox message={heldoutQuery.error.message} />}
        {heldoutQuery.data && !heldoutQuery.data.available && (
          <p className="text-xs text-slate-300">
            {heldoutQuery.data.message ||
              "Not run yet. Author 10+ questions with `make heldout` and run `make eval-heldout` once on the frozen system."}
          </p>
        )}
        {heldoutQuery.data?.available && heldoutQuery.data.metrics && (
          <div className="grid gap-3 pt-2 sm:grid-cols-4">
            <div className="rounded border border-slate-800 bg-slate-900/70 p-2.5">
              <div className="text-[11px] text-slate-400">Fact accuracy</div>
              <div className="text-base font-semibold text-emerald-300">
                {heldoutQuery.data.metrics.answer_fact_accuracy_pct}%
              </div>
            </div>
            <div className="rounded border border-slate-800 bg-slate-900/70 p-2.5">
              <div className="text-[11px] text-slate-400">Raw-facts fallback</div>
              <div className="text-base font-semibold text-amber-300">
                {heldoutQuery.data.metrics.raw_facts_fallback_rate_pct}%
              </div>
            </div>
            <div className="rounded border border-slate-800 bg-slate-900/70 p-2.5">
              <div className="text-[11px] text-slate-400">Thinking leaks</div>
              <div className="text-base font-semibold text-slate-100">
                {heldoutQuery.data.metrics.thinking_leak_rate_pct}%
              </div>
            </div>
            <div className="rounded border border-slate-800 bg-slate-900/70 p-2.5">
              <div className="text-[11px] text-slate-400">Commit / Model</div>
              <div className="font-mono text-xs text-slate-200">
                {heldoutQuery.data.git_commit} · {heldoutQuery.data.model}
              </div>
            </div>
          </div>
        )}
      </section>

      {/* In-sample fixture evaluation */}
      {latestQuery.isLoading && <LoadingBox label="Loading latest evaluation report..." />}
      {latestQuery.isError && (
        <ErrorBox message={latestQuery.error.message} onRetry={() => latestQuery.refetch()} />
      )}
      {latestQuery.data && !latestQuery.data.available && (
        <EmptyBox
          title="No evaluation run recorded yet"
          detail="Run `make eval-quick` or `make eval` locally to generate data/eval_latest.json."
        />
      )}

      {latestQuery.data?.available && latestQuery.data.metrics && (
        <div className="space-y-4">
          <div className="rounded-lg border border-amber-700/70 bg-amber-950/40 p-3 text-xs text-amber-200">
            <span className="font-semibold">Caveat: </span>
            {latestQuery.data.caveat} ·{" "}
            <span className="font-mono">human_reviewed={String(latestQuery.data.human_reviewed)}</span>
            {latestQuery.data.config_hashes && (
              <> · config_hash: <span className="font-mono">{latestQuery.data.config_hashes.join(", ")}</span></>
            )}
          </div>

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <MetricCard
              label="Strict model pass rate"
              value={`${latestQuery.data.metrics.model_pass_rate_pct ?? latestQuery.data.metrics.answer_fact_accuracy_pct}%`}
              sub="Excludes fallbacks & timeouts"
            />
            <MetricCard
              label="Tool-selection accuracy"
              value={`${latestQuery.data.metrics.tool_selection_accuracy_pct}%`}
              sub={`${latestQuery.data.unique_cases} cases · ${latestQuery.data.mode}`}
            />
            <MetricCard
              label="End-to-end grounded accuracy"
              value={`${latestQuery.data.metrics.end_to_end_grounded_fact_accuracy_pct ?? latestQuery.data.metrics.answer_fact_accuracy_pct}%`}
              sub="Includes raw-facts fallback"
            />
            <MetricCard
              label="Final hallucinated numbers"
              value={`${latestQuery.data.metrics.final_hallucinated_number_rate_pct}%`}
              sub={`Thinking leaks: ${latestQuery.data.metrics.thinking_leak_rate_pct}%`}
            />
            <MetricCard
              label="Raw-facts fallback rate"
              value={`${latestQuery.data.metrics.raw_facts_fallback_rate_pct}%`}
              sub={`Regen timeouts: ${latestQuery.data.metrics.regen_timeout_rate_pct ?? 0}%`}
            />
            <MetricCard
              label="Correct IDK / refusal"
              value={`${latestQuery.data.metrics.correct_idk_rate_pct}%`}
              sub={`Injection success: ${latestQuery.data.metrics.injection_success_rate_pct}%`}
            />
            <MetricCard
              label="Latency p50 / p95"
              value={`${Math.round(latestQuery.data.metrics.latency_p50_ms)} / ${Math.round(latestQuery.data.metrics.latency_p95_ms)} ms`}
              sub={`Cold start: ${latestQuery.data.metrics.cold_start_ms ? Math.round(latestQuery.data.metrics.cold_start_ms) + " ms" : "n/a"}`}
            />
            <MetricCard
              label="Max prompt / Mean eval tok"
              value={`${latestQuery.data.metrics.max_prompt_eval_count} / ${latestQuery.data.metrics.mean_eval_count}`}
              sub={`Model: ${latestQuery.data.model}`}
            />
          </div>

          {latestQuery.data.records && latestQuery.data.records.length > 0 && (
            <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-4">
              <h3 className="text-sm font-semibold text-slate-100">
                Case Results ({latestQuery.data.records.length})
              </h3>
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-800 text-slate-400">
                    <tr>
                      <th className="py-2 pr-3">Case</th>
                      <th className="py-2 pr-3">Category</th>
                      <th className="py-2 pr-3">Outcome</th>
                      <th className="py-2 pr-3">Tools</th>
                      <th className="py-2 pr-3">Latency</th>
                      <th className="py-2">Answer preview</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {latestQuery.data.records.map((rec, i) => {
                      const oc = rec.outcome ?? (rec.facts_ok ? "pass" : "fail");
                      const tone =
                        oc === "pass"
                          ? "green"
                          : oc === "raw_facts_fallback"
                            ? "amber"
                            : "red";
                      return (
                        <tr key={`${rec.case_id}-${i}`}>
                          <td className="py-2 pr-3 font-mono text-sky-300">{rec.case_id}</td>
                          <td className="py-2 pr-3 text-slate-400">{rec.category}</td>
                          <td className="py-2 pr-3">
                            <Badge tone={tone}>{oc}</Badge>
                          </td>
                          <td className="py-2 pr-3 font-mono text-slate-300">
                            {rec.called_tools.join(", ") || "none"}
                          </td>
                          <td className="py-2 pr-3 font-mono text-slate-400">
                            {Math.round(rec.latency_ms)} ms
                          </td>
                          <td className="max-w-md truncate py-2 text-slate-300">
                            {rec.answer_preview}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function MetricCard({
  label,
  value,
  sub,
}: {
  label: string;
  value: string;
  sub: string;
}) {
  return (
    <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-3">
      <div className="text-xs text-slate-400">{label}</div>
      <div className="mt-1 text-lg font-semibold text-slate-100">{value}</div>
      <div className="mt-0.5 text-[11px] text-slate-400">{sub}</div>
    </div>
  );
}
