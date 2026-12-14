import { Suspense, lazy, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { Badge } from "../components/Badge";
import { SectionCard } from "../components/SectionCard";
import { EmptyBox, ErrorBox, LoadingBox } from "../components/StateBox";

const HardwareTopologyCard = lazy(
  () => import("../components/visuals/HardwareTopologyCard")
);

export function ToolInspectorPage({ scenario }: { scenario: string }) {
  const [selectedTool, setSelectedTool] = useState("get_memory");
  const [busArg, setBusArg] = useState("all");

  const toolsQuery = useQuery({
    queryKey: ["tools"],
    queryFn: api.getTools,
    staleTime: 300_000,
  });

  const activeToolMeta = toolsQuery.data?.find((t) => t.name === selectedTool);
  const hasBusArg = Boolean(activeToolMeta?.enum_args?.bus);

  const inspectQuery = useQuery({
    queryKey: ["inspect-tool", selectedTool, scenario, hasBusArg ? busArg : ""],
    queryFn: () =>
      api.inspectTool(selectedTool, scenario, hasBusArg ? busArg : undefined),
    enabled: Boolean(selectedTool),
  });

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-lg font-semibold tracking-tight text-slate-100">
          Hardware Topology &amp; Tool Inspector
        </h2>
        <p className="text-xs text-slate-400">
          Click any hardware module below or choose any registered tool to inspect redacted output, normalized envelope, and derived fields.
        </p>
      </div>

      <Suspense fallback={<LoadingBox label="Loading hardware topology blueprint..." />}>
        <HardwareTopologyCard
          scenario={scenario}
          onSelectTool={(toolName) => setSelectedTool(toolName)}
        />
      </Suspense>

      <SectionCard
        title="Typed Tool Envelope Inspector"
        subtitle={activeToolMeta?.description}
        action={
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Select tool"
              value={selectedTool}
              onChange={(e) => setSelectedTool(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs font-medium text-slate-100"
            >
              {(toolsQuery.data ?? []).map((t) => (
                <option key={t.name} value={t.name}>
                  {t.name} ({t.cache_class})
                </option>
              ))}
            </select>

            {hasBusArg && (
              <select
                aria-label="Bus filter"
                value={busArg}
                onChange={(e) => setBusArg(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs font-medium text-slate-100"
              >
                {(activeToolMeta?.enum_args.bus ?? ["all"]).map((val) => (
                  <option key={val} value={val}>
                    bus={val}
                  </option>
                ))}
              </select>
            )}

            <button
              type="button"
              onClick={() => inspectQuery.refetch()}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
            >
              Refresh
            </button>
          </div>
        }
      >
        {toolsQuery.isLoading && <LoadingBox label="Loading tool catalog..." />}
        {toolsQuery.isError && (
          <ErrorBox message={toolsQuery.error.message} onRetry={() => toolsQuery.refetch()} />
        )}
        {inspectQuery.isLoading && <LoadingBox label={`Inspecting ${selectedTool}...`} />}
        {inspectQuery.isError && (
          <ErrorBox message={inspectQuery.error.message} onRetry={() => inspectQuery.refetch()} />
        )}

        {inspectQuery.data && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-2">
              <Badge
                tone={
                  inspectQuery.data.envelope.status === "ok"
                    ? "green"
                    : inspectQuery.data.envelope.status === "partial"
                      ? "amber"
                      : "red"
                }
              >
                status: {inspectQuery.data.envelope.status}
              </Badge>
              <Badge tone="blue">confidence: {inspectQuery.data.envelope.confidence}</Badge>
              <Badge tone="slate">mode: {inspectQuery.data.mode}</Badge>
              {inspectQuery.data.envelope.unknown_reasons.map((r) => (
                <Badge key={r} tone="amber">
                  reason: {r}
                </Badge>
              ))}
            </div>

            {inspectQuery.data.envelope.notes.length > 0 && (
              <div className="rounded-lg border border-amber-800/60 bg-amber-950/30 p-3 text-xs text-amber-200 space-y-1">
                <div className="font-semibold">Notes &amp; Caveats</div>
                {inspectQuery.data.envelope.notes.map((n, i) => (
                  <p key={i}>• {n}</p>
                ))}
              </div>
            )}

            <div className="grid gap-4 lg:grid-cols-2">
              <div className="surface-subpanel rounded-lg p-3.5">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-cyan-300">
                  Derived Fields
                </h4>
                {Object.keys(inspectQuery.data.derived_fields).length === 0 ? (
                  <div className="mt-2">
                    <EmptyBox
                      title="No derived calculations"
                      detail="This tool exposes direct normalized fields in the envelope."
                    />
                  </div>
                ) : (
                  <pre className="mt-2 max-h-72 overflow-auto rounded bg-slate-950 p-3 font-mono text-[11px] text-emerald-300">
                    {JSON.stringify(inspectQuery.data.derived_fields, null, 2)}
                  </pre>
                )}
              </div>

              <div className="surface-subpanel rounded-lg p-3.5">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                  Redacted Raw Data
                </h4>
                <pre className="mt-2 max-h-72 overflow-auto rounded bg-slate-950 p-3 font-mono text-[11px] text-slate-300">
                  {inspectQuery.data.redacted_raw_output}
                </pre>
              </div>
            </div>

            <div className="surface-subpanel rounded-lg p-3.5">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                Normalized ToolEnvelope (sources: {inspectQuery.data.envelope.sources.join(", ") || "none"})
              </h4>
              <pre className="mt-2 max-h-80 overflow-auto rounded bg-slate-950 p-3 font-mono text-[11px] text-slate-300">
                {JSON.stringify(inspectQuery.data.envelope, null, 2)}
              </pre>
            </div>
          </div>
        )}
      </SectionCard>
    </div>
  );
}
