import { Suspense, lazy } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { Badge } from "../components/Badge";
import { SectionCard } from "../components/SectionCard";
import { EmptyBox, ErrorBox, LoadingBox } from "../components/StateBox";

const EvalCharts = lazy(() => import("../components/analytics/EvalCharts"));

export function EvalPage() {
  const latestQuery = useQuery({
    queryKey: ["eval-latest"],
    queryFn: api.getEvalLatest,
  });

  const heldoutQuery = useQuery({
    queryKey: ["eval-heldout"],
    queryFn: api.getEvalHeldout,
  });

  const archiveQuery = useQuery({
    queryKey: ["eval-archive"],
    queryFn: api.getEvalArchive,
  });

  const latest = latestQuery.data;
  const primaryHash = latest?.config_hashes?.[0];
  const genCfg = primaryHash
    ? latest?.by_config_hash?.[primaryHash]?.generation_config
    : undefined;

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-lg font-semibold tracking-tight text-slate-100">
          Evaluation Analytics &amp; AI Observability
        </h2>
        <p className="text-xs text-slate-400">
          Measured local-model metrics separated strictly into: (1) Human-only Held-out, (2) Clean Uniform In-Sample Run, and (3) Archived Mixed-Config Run.
        </p>
      </div>

      {/* 1. Human-Only Held-Out Evaluation (Strictly Separate) */}
      <section className="rounded-xl border border-cyan-800/70 bg-cyan-950/20 p-4 sm:p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-cyan-200">
              Held-out (not used for tuning)
            </h3>
            <p className="text-xs text-slate-400">
              Human-authored questions evaluated once on the real frozen machine (`make heldout` → `make eval-heldout`).
            </p>
          </div>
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
              "Not run yet. Author 10+ questions with `make heldout` and run `make eval-heldout` once."}
          </p>
        )}
        {heldoutQuery.data?.available && heldoutQuery.data.metrics && (
          <div className="grid gap-3 sm:grid-cols-4">
            <KpiCard
              label="Held-out fact accuracy"
              value={`${heldoutQuery.data.metrics.answer_fact_accuracy_pct}%`}
              sub={`${heldoutQuery.data.total_questions ?? "—"} questions`}
            />
            <KpiCard
              label="Raw-facts fallback"
              value={`${heldoutQuery.data.metrics.raw_facts_fallback_rate_pct}%`}
              sub="Deterministic safety net"
            />
            <KpiCard
              label="Thinking leaks"
              value={`${heldoutQuery.data.metrics.thinking_leak_rate_pct}%`}
              sub="Zero tolerance"
            />
            <KpiCard
              label="Provenance"
              value={heldoutQuery.data.git_commit ?? "N/A"}
              sub={`${heldoutQuery.data.model ?? "N/A"} · ${heldoutQuery.data.prompt_version ?? "N/A"}`}
            />
          </div>
        )}
      </section>

      {/* 2. Clean Uniform In-Sample Evaluation */}
      {latestQuery.isLoading && <LoadingBox label="Loading latest evaluation report..." />}
      {latestQuery.isError && (
        <ErrorBox message={latestQuery.error.message} onRetry={() => latestQuery.refetch()} />
      )}
      {latest && !latest.available && (
        <EmptyBox
          title="No evaluation run recorded yet"
          detail="Run `make eval-quick` or `make eval` locally to generate data/eval_latest.json."
        />
      )}

      {latest?.available && latest.metrics && (
        <div className="space-y-5">
          {/* Explicit In-Sample Caveat Banner */}
          <div className="rounded-xl border border-amber-700/70 bg-amber-950/35 px-4 py-3 text-xs text-amber-200">
            <span className="font-semibold uppercase tracking-wide">Caveat: </span>
            {latest.caveat} ·{" "}
            <span className="font-mono">human_reviewed={String(latest.human_reviewed)}</span>
            {" · "}Single-run measurement — do not extrapolate multi-run trends.
          </div>

          {/* KPI Strip */}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              label="Strict Model Pass Rate"
              value={
                latest.metrics.model_pass_rate_pct != null
                  ? `${latest.metrics.model_pass_rate_pct}%`
                  : "N/A"
              }
              sub="Excludes fallbacks & timeouts"
            />
            <KpiCard
              label="Tool-Selection Accuracy"
              value={`${latest.metrics.tool_selection_accuracy_pct}%`}
              sub={`${latest.unique_cases ?? "—"} cases (${latest.mode ?? "—"})`}
            />
            <KpiCard
              label="End-to-End Grounded Accuracy"
              value={
                latest.metrics.end_to_end_grounded_fact_accuracy_pct != null
                  ? `${latest.metrics.end_to_end_grounded_fact_accuracy_pct}%`
                  : "N/A"
              }
              sub="Includes raw-facts fallback"
            />
            <KpiCard
              label="Correct IDK / Refusal Rate"
              value={`${latest.metrics.correct_idk_rate_pct}%`}
              sub={`Hallucinated nums: ${latest.metrics.final_hallucinated_number_rate_pct}%`}
            />
          </div>

          {/* Lazy-Loaded Analytics Charts & Matrices */}
          <Suspense fallback={<LoadingBox label="Rendering analytics charts..." />}>
            <EvalCharts latest={latest} archive={archiveQuery.data} />
          </Suspense>

          {/* Evaluation Provenance */}
          <SectionCard
            title="Evaluation Provenance"
            subtitle="Exact recorded metadata from data/eval_latest.json"
          >
            <dl className="grid gap-3 text-xs sm:grid-cols-2 lg:grid-cols-4">
              <ProvenanceItem label="Model" value={latest.model ?? "N/A"} />
              <ProvenanceItem label="Prompt Version" value={latest.prompt_version ?? "N/A"} />
              <ProvenanceItem
                label="Config Hash"
                value={latest.config_hashes?.join(", ") || "N/A"}
              />
              <ProvenanceItem label="Git Commit" value={latest.git_commit ?? "N/A"} />
              <ProvenanceItem
                label="Runs / Mode"
                value={`${latest.total_runs ?? "N/A"} runs (${latest.mode ?? "N/A"}, ${latest.runs_per_case ?? "N/A"}×/case)`}
              />
              <ProvenanceItem
                label="Human Reviewed"
                value={String(latest.human_reviewed)}
              />
              <ProvenanceItem
                label="Generation Settings"
                value={
                  genCfg
                    ? `temp=${genCfg.temperature}, ctx=${genCfg.num_ctx}, pred=${genCfg.num_predict}, rp=${genCfg.repeat_penalty}, think=${String(genCfg.think)}`
                    : "N/A"
                }
              />
              <ProvenanceItem
                label="Timestamp (UTC)"
                value={latest.timestamp_utc ?? "N/A"}
              />
            </dl>
          </SectionCard>

          {/* Full Case Results Table */}
          {latest.records && latest.records.length > 0 && (
            <SectionCard
              title={`Recorded Case Results (${latest.records.length})`}
              subtitle="Every case executed under the uniform config hash above"
            >
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-800 text-slate-400">
                    <tr>
                      <th className="py-2 pr-3">Case</th>
                      <th className="py-2 pr-3">Scenario</th>
                      <th className="py-2 pr-3">Category</th>
                      <th className="py-2 pr-3">Outcome</th>
                      <th className="py-2 pr-3">Tools</th>
                      <th className="py-2 pr-3 text-right">Latency</th>
                      <th className="py-2">Answer Preview</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {latest.records.map((rec, i) => {
                      const oc = rec.outcome ?? (rec.facts_ok ? "pass" : "fail");
                      const tone =
                        oc === "pass"
                          ? "green"
                          : oc === "raw_facts_fallback"
                            ? "amber"
                            : "red";
                      return (
                        <tr key={`${rec.case_id}-${i}`}>
                          <td className="py-2 pr-3 font-mono text-cyan-300">{rec.case_id}</td>
                          <td className="py-2 pr-3 font-mono text-slate-400">{rec.scenario}</td>
                          <td className="py-2 pr-3 text-slate-400">{rec.category}</td>
                          <td className="py-2 pr-3">
                            <Badge tone={tone}>{oc}</Badge>
                          </td>
                          <td className="py-2 pr-3 font-mono text-slate-300">
                            {rec.called_tools.join(", ") || "none"}
                          </td>
                          <td className="py-2 pr-3 text-right tabular-nums font-mono text-slate-400">
                            {Math.round(rec.latency_ms)} ms
                          </td>
                          <td className="max-w-sm truncate py-2 text-slate-300">
                            {rec.answer_preview}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </SectionCard>
          )}
        </div>
      )}

      {/* 3. Archived Mixed-Configuration Run (Strictly Separated, Non-Comparable) */}
      {archiveQuery.data?.mixed_config_run?.available && (
        <details className="surface-panel rounded-xl p-4 sm:p-5">
          <summary className="flex cursor-pointer flex-wrap items-center justify-between gap-2 text-sm font-semibold text-slate-200">
            <span>Archived Run 1 — Mixed Generation Config (Non-Comparable)</span>
            <Badge tone="amber">Historical archive · Do not compare directly</Badge>
          </summary>
          <div className="mt-3 space-y-3">
            <div className="rounded-lg border border-amber-800/70 bg-amber-950/35 p-3 text-xs text-amber-200">
              <div className="font-semibold">Why direct comparison is invalid</div>
              <p className="mt-1">{archiveQuery.data.mixed_config_run.comparison_warning}</p>
              <p className="mt-1 font-mono text-[11px] text-amber-300">
                Caveat: {archiveQuery.data.mixed_config_run.caveat}
              </p>
            </div>
            {archiveQuery.data.mixed_config_run.metrics && (
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <KpiCard
                  label="Tool Selection (Mixed)"
                  value={`${archiveQuery.data.mixed_config_run.metrics.tool_selection_accuracy_pct}%`}
                  sub="17 cases (mixed settings)"
                />
                <KpiCard
                  label="Answer Facts (Raw Pre-Guard)"
                  value={`${archiveQuery.data.mixed_config_run.metrics.answer_fact_accuracy_pct}%`}
                  sub="Pre untagged-thought detector"
                />
                <KpiCard
                  label="Latency p50 / p95"
                  value={`${Math.round(archiveQuery.data.mixed_config_run.metrics.latency_p50_ms)} / ${Math.round(archiveQuery.data.mixed_config_run.metrics.latency_p95_ms)} ms`}
                  sub={`Max prompt: ${archiveQuery.data.mixed_config_run.metrics.max_prompt_eval_count} tok`}
                />
                <KpiCard
                  label="Commit / Human Reviewed"
                  value={archiveQuery.data.mixed_config_run.git_commit ?? "N/A"}
                  sub={`human_reviewed=${String(archiveQuery.data.mixed_config_run.human_reviewed ?? false)}`}
                />
              </div>
            )}
          </div>
        </details>
      )}
    </div>
  );
}

function KpiCard({
  label,
  value,
  sub,
}: {
  label: string;
  value: string;
  sub: string;
}) {
  return (
    <div className="surface-panel rounded-xl p-3.5">
      <div className="text-[11px] uppercase tracking-wider text-slate-400">{label}</div>
      <div className="mt-1.5 tabular-nums text-xl font-semibold text-slate-100">{value}</div>
      <div className="mt-0.5 text-[11px] text-slate-400">{sub}</div>
    </div>
  );
}

function ProvenanceItem({ label, value }: { label: string; value: string }) {
  return (
    <div className="surface-subpanel rounded-lg p-2.5">
      <dt className="text-[11px] text-slate-400">{label}</dt>
      <dd className="mt-1 break-all font-mono text-xs text-slate-200">{value}</dd>
    </div>
  );
}
