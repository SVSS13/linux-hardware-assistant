import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { Badge } from "../components/Badge";
import { SectionCard } from "../components/SectionCard";
import { EmptyBox, ErrorBox, LoadingBox } from "../components/StateBox";

export function SafetyPage() {
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["safety"],
    queryFn: api.getSafety,
  });

  if (isLoading) return <LoadingBox label="Loading safety policy & audit log..." />;
  if (isError) return <ErrorBox message={error.message} onRetry={() => refetch()} />;
  if (!data) return <EmptyBox title="No safety data" detail="Unable to load safety policy." />;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold tracking-tight text-slate-100">
            Safety, Privacy &amp; Allow-List Audit
          </h2>
          <p className="text-xs text-slate-400">
            Static argv command registry (`shell=False`), single narrow sudo rule, loopback egress guard, and blocked attempts.
          </p>
        </div>
        <button
          type="button"
          onClick={() => refetch()}
          className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
        >
          Refresh
        </button>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div className="surface-panel rounded-xl p-3.5">
          <div className="text-[11px] uppercase tracking-wider text-slate-400">Loopback Guard</div>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <Badge tone={data.loopback_guard.enforced ? "green" : "red"}>
              {data.loopback_guard.enforced ? "Enforced" : "Warning"}
            </Badge>
            <span className="font-mono text-xs text-slate-300">{data.loopback_guard.ollama_host}</span>
          </div>
        </div>

        <div className="surface-panel rounded-xl p-3.5">
          <div className="text-[11px] uppercase tracking-wider text-slate-400">Shell Execution</div>
          <div className="mt-2">
            <Badge tone="green">
              {data.shell_execution ? "Enabled" : "Disabled (shell=False)"}
            </Badge>
          </div>
        </div>

        <div className="surface-panel rounded-xl p-3.5">
          <div className="text-[11px] uppercase tracking-wider text-slate-400">CORS / Surface</div>
          <div className="mt-2">
            <Badge tone="green">
              {data.loopback_guard.wildcard_cors ? "Wildcard" : "No wildcard · Read-only"}
            </Badge>
          </div>
        </div>

        <div className="surface-panel rounded-xl p-3.5">
          <div className="text-[11px] uppercase tracking-wider text-slate-400">Blocked Attempts</div>
          <div className="mt-1 tabular-nums text-2xl font-semibold text-slate-100">
            {data.blocked_attempts_count}
          </div>
        </div>
      </div>

      <SectionCard
        title={`Static Command Allow-List (${data.command_allowlist.length})`}
        subtitle="Only these immutable argv tuples may ever be executed; no free-text command slots exist."
      >
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th className="py-2 pr-3">Command ID</th>
                <th className="py-2 pr-3">Exact argv</th>
                <th className="py-2 pr-3">Privilege</th>
                <th className="py-2">Description</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {data.command_allowlist.map((cmd) => (
                <tr key={cmd.command_id}>
                  <td className="py-2 pr-3 font-mono text-cyan-300">{cmd.command_id}</td>
                  <td className="py-2 pr-3 font-mono text-slate-200">{cmd.argv.join(" ")}</td>
                  <td className="py-2 pr-3">
                    {cmd.requires_sudo ? (
                      <Badge tone="amber">sudo -n only</Badge>
                    ) : (
                      <Badge tone="green">non-root</Badge>
                    )}
                  </td>
                  <td className="py-2 text-slate-300">{cmd.description}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </SectionCard>

      <SectionCard
        title={`Blocked Attempts Log (${data.blocked_attempts.length})`}
        subtitle="Unknown tool names, invalid enum arguments, or unlisted file reads rejected before execution."
      >
        {data.blocked_attempts.length === 0 ? (
          <EmptyBox
            title="No blocked attempts recorded"
            detail="Any rejected tool call or file-read attempt in this API process will be logged here."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Timestamp</th>
                  <th className="py-2 pr-3">Category</th>
                  <th className="py-2 pr-3">Target</th>
                  <th className="py-2">Reason</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {data.blocked_attempts.map((a, i) => (
                  <tr key={`${a.timestamp}-${i}`}>
                    <td className="py-2 pr-3 font-mono text-slate-400">{a.timestamp}</td>
                    <td className="py-2 pr-3">
                      <Badge tone="red">{a.category}</Badge>
                    </td>
                    <td className="py-2 pr-3 font-mono text-rose-300">{a.target}</td>
                    <td className="py-2 text-slate-300">{a.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </SectionCard>
    </div>
  );
}
