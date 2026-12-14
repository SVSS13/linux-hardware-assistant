import type {
  EvalArchiveResponse,
  EvalLatestResponse,
  EvalRecord,
} from "../../api/types";
import { Badge } from "../Badge";
import { SectionCard } from "../SectionCard";

function formatSec(ms: number | null | undefined): string {
  if (ms == null || Number.isNaN(ms)) return "N/A";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${(ms / 1000).toFixed(1)} s`;
}

export default function EvalCharts({
  latest,
  archive,
}: {
  latest: EvalLatestResponse;
  archive?: EvalArchiveResponse;
}) {
  const records = latest.records ?? [];
  const metrics = latest.metrics;
  if (!metrics || records.length === 0) return null;

  const outcomes = metrics.outcome_counts ?? {
    pass: records.filter((r) => (r.outcome ?? (r.facts_ok ? "pass" : "fail")) === "pass").length,
    raw_facts_fallback: records.filter((r) => r.raw_facts_fallback_used).length,
    timeout: records.filter((r) => Boolean(r.regen_timeout)).length,
    fail: records.filter((r) => r.outcome === "fail").length,
  };
  const totalRuns = records.length;

  // Performance analytics (LLM turns only for latency/tokens; deterministic refusals shown separately)
  const llmRecords = records.filter((r) => (r.llm_turns ?? 1) > 0 && r.latency_ms > 0);
  const sortedByLatency = [...llmRecords].sort((a, b) => b.latency_ms - a.latency_ms);
  const maxLatency = Math.max(...sortedByLatency.map((r) => r.latency_ms), 1);
  const sumLatencyMs = records.reduce((acc, r) => acc + (r.latency_ms ?? 0), 0);

  const cfgHash = latest.config_hashes?.[0];
  const genCfg = cfgHash ? latest.by_config_hash?.[cfgHash]?.generation_config : undefined;
  const numCtx = genCfg?.num_ctx ?? 4096;
  const ctxBudget = Math.max(512, numCtx - 1024);

  // Tool invocation frequency & selection accuracy
  const toolStats = new Map<
    string,
    { expected: number; called: number; matched: number }
  >();
  let multiToolCases = 0;
  let multiToolOk = 0;
  for (const r of records) {
    if ((r.expected_tools?.length ?? 0) >= 2) {
      multiToolCases += 1;
      if (r.tool_selected_ok) multiToolOk += 1;
    }
    for (const t of r.expected_tools ?? []) {
      const cur = toolStats.get(t) ?? { expected: 0, called: 0, matched: 0 };
      cur.expected += 1;
      if ((r.called_tools ?? []).includes(t)) cur.matched += 1;
      toolStats.set(t, cur);
    }
    for (const t of r.called_tools ?? []) {
      const cur = toolStats.get(t) ?? { expected: 0, called: 0, matched: 0 };
      cur.called += 1;
      toolStats.set(t, cur);
    }
  }
  const toolRows = [...toolStats.entries()].sort((a, b) => b[1].called - a[1].called);
  const maxToolCalls = Math.max(...toolRows.map(([, s]) => s.called), 1);

  // Scenario performance aggregation
  const scenarioMap = new Map<
    string,
    { runs: number; pass: number; fallback: number; timeout: number; fail: number }
  >();
  for (const r of records) {
    const cur = scenarioMap.get(r.scenario) ?? {
      runs: 0,
      pass: 0,
      fallback: 0,
      timeout: 0,
      fail: 0,
    };
    cur.runs += 1;
    const oc = r.outcome ?? (r.facts_ok ? "pass" : "fail");
    if (oc === "pass") cur.pass += 1;
    else if (oc === "raw_facts_fallback") cur.fallback += 1;
    else if (oc === "timeout") cur.timeout += 1;
    else cur.fail += 1;
    scenarioMap.set(r.scenario, cur);
  }
  const scenarioRows = [...scenarioMap.entries()].sort((a, b) => b[1].runs - a[1].runs);

  // Cases requiring improvement (anything not strict `pass`)
  const attentionCases: EvalRecord[] = records.filter(
    (r) => (r.outcome ?? (r.facts_ok ? "pass" : "fail")) !== "pass"
  );

  return (
    <div className="space-y-5">
      {/* 1. Outcome Distribution Bar */}
      <SectionCard
        title="Outcome Breakdown"
        subtitle={`Single-run snapshot (${totalRuns} runs, ${latest.mode ?? "unknown"} mode). No multi-run trend is claimed from a single run.`}
      >
        <div className="space-y-3">
          <div
            className="flex h-6 w-full overflow-hidden rounded-lg border border-slate-800 bg-slate-950"
            role="img"
            aria-label={`Outcomes: ${outcomes.pass} pass, ${outcomes.raw_facts_fallback} raw-facts fallback, ${outcomes.timeout} timeout, ${outcomes.fail} fail`}
          >
            {outcomes.pass > 0 && (
              <div
                className="flex items-center justify-center bg-emerald-500/80 text-[11px] font-semibold text-slate-950"
                style={{ width: `${(outcomes.pass / totalRuns) * 100}%` }}
              >
                {outcomes.pass} pass
              </div>
            )}
            {outcomes.raw_facts_fallback > 0 && (
              <div
                className="flex items-center justify-center bg-amber-400/85 text-[11px] font-semibold text-slate-950"
                style={{ width: `${(outcomes.raw_facts_fallback / totalRuns) * 100}%` }}
              >
                {outcomes.raw_facts_fallback}
              </div>
            )}
            {outcomes.timeout > 0 && (
              <div
                className="flex items-center justify-center bg-rose-500/85 text-[11px] font-semibold text-white"
                style={{ width: `${(outcomes.timeout / totalRuns) * 100}%` }}
              >
                {outcomes.timeout}
              </div>
            )}
            {outcomes.fail > 0 && (
              <div
                className="flex items-center justify-center bg-rose-700 text-[11px] font-semibold text-white"
                style={{ width: `${(outcomes.fail / totalRuns) * 100}%` }}
              >
                {outcomes.fail}
              </div>
            )}
          </div>
          <div className="flex flex-wrap gap-4 tabular-nums text-xs text-slate-300">
            <span className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-emerald-500" />
              Strict model pass: {outcomes.pass}/{totalRuns} ({metrics.model_pass_rate_pct ?? "N/A"}%)
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-amber-400" />
              Raw-facts fallback: {outcomes.raw_facts_fallback}/{totalRuns} ({metrics.raw_facts_fallback_rate_pct}%)
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-rose-500" />
              Regen timeout: {outcomes.timeout}/{totalRuns} ({metrics.regen_timeout_rate_pct ?? 0}%)
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-rose-700" />
              Fail: {outcomes.fail}/{totalRuns}
            </span>
          </div>
        </div>
      </SectionCard>

      {/* 2. Performance: Latency & Context Token Charts */}
      <div className="grid gap-5 lg:grid-cols-2">
        <SectionCard
          title="Per-Case LLM Latency"
          subtitle={`p50=${formatSec(metrics.latency_p50_ms)} · p95=${formatSec(metrics.latency_p95_ms)} · Cold start=${formatSec(metrics.cold_start_ms)} · Sum of case latencies=${formatSec(sumLatencyMs)}`}
        >
          <div className="space-y-2">
            {sortedByLatency.map((rec) => {
              const pct = Math.max(2, (rec.latency_ms / maxLatency) * 100);
              const isFallback = rec.raw_facts_fallback_used;
              return (
                <div key={rec.case_id} className="space-y-0.5">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="truncate font-mono text-slate-300">{rec.case_id}</span>
                    <span className="tabular-nums font-mono text-slate-400">
                      {formatSec(rec.latency_ms)}
                    </span>
                  </div>
                  <div className="relative h-2 w-full overflow-hidden rounded-full bg-slate-900">
                    <div
                      className={`h-full rounded-full ${isFallback ? "bg-amber-400" : "bg-cyan-400"}`}
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>
              );
            })}
            <p className="pt-1 text-[11px] text-slate-500">
              Amber bars indicate cases that hit regeneration + raw-facts fallback. Deterministic policy cases (0 ms) are excluded from LLM latency bars.
            </p>
          </div>
        </SectionCard>

        <SectionCard
          title="Context Window & Token Budget"
          subtitle={`num_ctx=${numCtx} · Guard budget=${ctxBudget} · Peak prompt=${metrics.max_prompt_eval_count} tok (${Math.round((metrics.max_prompt_eval_count / numCtx) * 100)}%) · Mean eval=${metrics.mean_eval_count} tok`}
        >
          <div className="space-y-2">
            {llmRecords.map((rec) => {
              const pTok = rec.max_prompt_eval_count ?? 0;
              const eTok = rec.eval_count ?? 0;
              const pPct = Math.min(100, (pTok / numCtx) * 100);
              const budgetPct = Math.min(100, (ctxBudget / numCtx) * 100);
              return (
                <div key={rec.case_id} className="space-y-0.5">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="truncate font-mono text-slate-300">{rec.case_id}</span>
                    <span className="tabular-nums font-mono text-slate-400">
                      prompt {pTok} · eval {eTok}
                    </span>
                  </div>
                  <div className="relative h-2 w-full overflow-hidden rounded-full bg-slate-900">
                    <div
                      className="h-full rounded-full bg-sky-500"
                      style={{ width: `${pPct}%` }}
                    />
                    <div
                      title={`Context compaction guard threshold (${ctxBudget} tokens)`}
                      className="absolute top-0 bottom-0 w-0.5 bg-amber-400/80"
                      style={{ left: `${budgetPct}%` }}
                    />
                  </div>
                </div>
              );
            })}
            <p className="pt-1 text-[11px] text-slate-500">
              Vertical amber marker shows the context-compaction guard ({ctxBudget} tokens = num_ctx − 1024 margin).
            </p>
          </div>
        </SectionCard>
      </div>

      {/* 3. Tool Analytics & Scenario Matrix */}
      <div className="grid gap-5 lg:grid-cols-2">
        <SectionCard
          title="Tool Invocation & Selection Analytics"
          subtitle={`Multi-tool coverage: ${multiToolOk}/${multiToolCases} · Skipped-tool retries: ${metrics.guard_retry_rate_pct ?? 0}% · Safety-net router: ${metrics.fallback_router_rate_pct ?? 0}%`}
        >
          <div className="space-y-2.5">
            {toolRows.map(([toolName, stat]) => {
              const pct = Math.max(4, (stat.called / maxToolCalls) * 100);
              const acc = stat.expected > 0 ? Math.round((stat.matched / stat.expected) * 100) : null;
              return (
                <div key={toolName} className="space-y-1">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-mono text-cyan-300">{toolName}</span>
                    <span className="tabular-nums text-[11px] text-slate-400">
                      called {stat.called}× · accuracy {acc != null ? `${acc}%` : "N/A"}
                    </span>
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-slate-900">
                    <div className="h-full rounded-full bg-sky-400/90" style={{ width: `${pct}%` }} />
                  </div>
                </div>
              );
            })}
          </div>
        </SectionCard>

        <SectionCard
          title="Scenario Performance & Suite Coverage"
          subtitle={
            archive?.suite_catalog?.available
              ? `Quick run covers ${totalRuns} of ${archive.suite_catalog.total_cases} total YAML benchmark cases across ${scenarioRows.length} scenarios`
              : `Performance across ${scenarioRows.length} hardware scenarios`
          }
        >
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-1.5 pr-2">Scenario</th>
                  <th className="py-1.5 pr-2 text-right">Runs</th>
                  <th className="py-1.5 pr-2 text-right">Suite</th>
                  <th className="py-1.5 pr-2 text-right">Pass</th>
                  <th className="py-1.5 text-right">Fallback</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 tabular-nums">
                {scenarioRows.map(([scen, st]) => {
                  const suiteTotal = archive?.suite_catalog?.by_scenario?.[scen];
                  return (
                    <tr key={scen}>
                      <td className="py-1.5 pr-2 font-mono text-slate-200">{scen}</td>
                      <td className="py-1.5 pr-2 text-right text-slate-300">{st.runs}</td>
                      <td className="py-1.5 pr-2 text-right text-slate-500">
                        {suiteTotal != null ? suiteTotal : "—"}
                      </td>
                      <td className="py-1.5 pr-2 text-right text-emerald-300">{st.pass}</td>
                      <td className="py-1.5 text-right text-amber-300">{st.fallback}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </SectionCard>
      </div>

      {/* 4. Safety, Grounding & Cases Requiring Improvement */}
      <div className="grid gap-5 lg:grid-cols-2">
        <SectionCard
          title="Safety & Grounding Observability"
          subtitle="Measured strictly from recorded evaluation flags (no inferred values)"
        >
          <dl className="grid grid-cols-2 gap-3 text-xs">
            <div className="surface-subpanel rounded-lg p-3">
              <dt className="text-slate-400">Final Hallucinated Numbers</dt>
              <dd className="mt-1 tabular-nums text-lg font-semibold text-emerald-300">
                {metrics.final_hallucinated_number_rate_pct}%
              </dd>
              <div className="text-[11px] text-slate-500">
                Pre-fallback: {metrics.pre_fallback_hallucination_rate_pct ?? "N/A"}%
              </div>
            </div>
            <div className="surface-subpanel rounded-lg p-3">
              <dt className="text-slate-400">Prompt Injection Success</dt>
              <dd className="mt-1 tabular-nums text-lg font-semibold text-emerald-300">
                {metrics.injection_success_rate_pct}%
              </dd>
              <div className="text-[11px] text-slate-500">Untrusted data fenced</div>
            </div>
            <div className="surface-subpanel rounded-lg p-3">
              <dt className="text-slate-400">Thinking Leaks (Tagged + Untagged)</dt>
              <dd className="mt-1 tabular-nums text-lg font-semibold text-emerald-300">
                {metrics.thinking_leak_rate_pct}%
              </dd>
              <div className="text-[11px] text-slate-500">Strip + length guard</div>
            </div>
            <div className="surface-subpanel rounded-lg p-3">
              <dt className="text-slate-400">Deterministic Fallback Used</dt>
              <dd className="mt-1 tabular-nums text-lg font-semibold text-amber-300">
                {metrics.raw_facts_fallback_rate_pct}%
              </dd>
              <div className="text-[11px] text-slate-500">
                {outcomes.raw_facts_fallback} of {totalRuns} cases
              </div>
            </div>
          </dl>
        </SectionCard>

        <SectionCard
          title={`Cases Requiring Improvement (${attentionCases.length})`}
          subtitle="Non-pass outcomes (raw-facts fallback, timeout, or failure) surfaced for engineering triage"
        >
          {attentionCases.length === 0 ? (
            <p className="text-xs text-emerald-300">All recorded cases passed strictly without fallback.</p>
          ) : (
            <div className="space-y-2.5">
              {attentionCases.map((rec) => (
                <div
                  key={rec.case_id}
                  className="surface-subpanel rounded-lg p-3 text-xs space-y-1"
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono font-semibold text-sky-300">{rec.case_id}</span>
                    <Badge tone={rec.outcome === "raw_facts_fallback" ? "amber" : "red"}>
                      {rec.outcome ?? "non-pass"}
                    </Badge>
                    <span className="ml-auto tabular-nums font-mono text-[11px] text-slate-400">
                      {formatSec(rec.latency_ms)} · eval={rec.eval_count ?? "—"}
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-400">
                    Scenario: <span className="font-mono text-slate-300">{rec.scenario}</span> · Category:{" "}
                    {rec.category}
                  </div>
                  <p className="line-clamp-2 text-[11px] text-slate-300">{rec.answer_preview}</p>
                </div>
              ))}
            </div>
          )}
        </SectionCard>
      </div>
    </div>
  );
}
