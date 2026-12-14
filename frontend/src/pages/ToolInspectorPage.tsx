import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { Badge } from "../components/Badge";
import { EmptyBox, ErrorBox, LoadingBox } from "../components/StateBox";

export function ToolInspectorPage({ scenario }: { scenario: string }) {
  const [selectedTool, setSelectedTool] = useState("get_memory");
  const [busArg, setBusArg] = useState("all");

  const toolsQuery = useQuery({
    queryKey: ["tools"],
    queryFn: api.getTools,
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
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-100">Tool Inspector</h2>
          <p className="text-xs text-slate-400">
            Inspect redacted output, normalized envelope, and derived fields for any registered read-only tool.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Select tool"
            value={selectedTool}
            onChange={(e) => setSelectedTool(e.target.value)}
            className="rounded-md border border-slate-700 bg-slate-900 px-3 py-1.5 text-sm text-slate-100"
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
              className="rounded-md border border-slate-700 bg-slate-900 px-3 py-1.5 text-sm text-slate-100"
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
            className="rounded-md border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-100 hover:bg-slate-700"
          >
            Refresh
          </button>
        </div>
      </div>

      {toolsQuery.isLoading && <LoadingBox label="Loading tool catalog..." />}
      {toolsQuery.isError && (
        <ErrorBox message={toolsQuery.error.message} onRetry={() => toolsQuery.refetch()} />
      )}

      {activeToolMeta && (
        <div className="rounded-lg border border-slate-800 bg-slate-900/50 px-4 py-2.5 text-xs text-slate-300">
          <span className="font-mono font-semibold text-sky-300">{activeToolMeta.name}</span> —{" "}
          {activeToolMeta.description}
        </div>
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
            <Badge tone="blue">
              confidence: {inspectQuery.data.envelope.confidence}
            </Badge>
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
            <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-4">
              <h3 className="text-sm font-semibold text-slate-100">Derived Fields</h3>
              {Object.keys(inspectQuery.data.derived_fields).length === 0 ? (
                <div className="mt-2">
                  <EmptyBox
                    title="No extra derived fields"
                    detail="This tool reports direct normalized fields in the envelope."
                  />
                </div>
              ) : (
                <pre className="mt-2 max-h-80 overflow-auto rounded bg-slate-950 p-3 font-mono text-xs text-emerald-300">
                  {JSON.stringify(inspectQuery.data.derived_fields, null, 2)}
                </pre>
              )}
            </div>

            <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-4">
              <h3 className="text-sm font-semibold text-slate-100">Redacted Output Data</h3>
              <pre className="mt-2 max-h-80 overflow-auto rounded bg-slate-950 p-3 font-mono text-xs text-slate-300">
                {inspectQuery.data.redacted_raw_output}
              </pre>
            </div>
          </div>

          <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-4">
            <h3 className="text-sm font-semibold text-slate-100">
              Normalized ToolEnvelope (sources: {inspectQuery.data.envelope.sources.join(", ") || "none"})
            </h3>
            <pre className="mt-2 max-h-96 overflow-auto rounded bg-slate-950 p-3 font-mono text-xs text-slate-300">
              {JSON.stringify(inspectQuery.data.envelope, null, 2)}
            </pre>
          </div>
        </div>
      )}
    </div>
  );
}
