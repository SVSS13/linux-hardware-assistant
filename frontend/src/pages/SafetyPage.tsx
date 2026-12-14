import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { Badge } from "../components/Badge";
import { EmptyBox, ErrorBox, LoadingBox } from "../components/StateBox";

export function SafetyPage() {
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["safety"],
    queryFn: api.getSafety,
  });

  if (isLoading) return <LoadingBox label="Loading safety registry..." />;
  if (isError) return <ErrorBox message={error.message} onRetry={() => refetch()} />;
  if (!data) return <EmptyBox title="No safety data" detail="Unable to load safety policy." />;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold text-slate-100">Safety &amp; Privacy Controls</h2>
          <p className="text-xs text-slate-400">
            Static command allow-list, single narrow sudo rule, loopback enforcement, and blocked-attempt audit log.
          </p>
        </div>
        <button
          type="button"
          onClick={() => refetch()}
          className="rounded-md border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
        >
          Refresh
        </button>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-3">
          <div className="text-xs text-slate-400">Loopback Guard</div>
          <div className="mt-1 flex items-center gap-2">
            <Badge tone={data.loopback_guard.enforced ? "green" : "red"}>
              {data.loopback_guard.enforced ? "Enforced" : "Warning"}
            </Badge>
            <span className="font-mono text-xs text-slate-300">{data.loopback_guard.ollama_host}</span>
          </div>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-3">
          <div className="text-xs text-slate-400">Arbitrary Shell Execution</div>
          <div className="mt-1">
            <Badge tone="green">{data.shell_execution ? "Enabled" : "Disabled (shell=False)"}</Badge>
          </div>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-3">
          <div className="text-xs text-slate-400">Wildcard CORS</div>
          <div className="mt-1">
            <Badge tone="green">{data.loopback_guard.wildcard_cors ? "Enabled" : "Disabled (loopback only)"}</Badge>
          </div>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-3">
          <div className="text-xs text-slate-400">Blocked Attempts</div>
          <div className="mt-1 text-lg font-semibold text-slate-100">
            {data.blocked_attempts_count}
          </div>
        </div>
      </div>

      <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-4">
        <h3 className="text-sm font-semibold text-slate-100">
          Static Command Allow-List ({data.command_allowlist.length})
        </h3>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th className="py-2 pr-3">ID</th>
                <th className="py-2 pr-3">Exact argv</th>
                <th className="py-2 pr-3">Root</th>
                <th className="py-2">Description</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {data.command_allowlist.map((cmd) => (
                <tr key={cmd.command_id}>
                  <td className="py-2 pr-3 font-mono text-sky-300">{cmd.command_id}</td>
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
      </div>

      <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-4">
        <h3 className="text-sm font-semibold text-slate-100">
          Blocked Attempts Log ({data.blocked_attempts.length})
        </h3>
        {data.blocked_attempts.length === 0 ? (
          <div className="mt-3">
            <EmptyBox
              title="No blocked attempts recorded"
              detail="Unknown tool names, invalid enum arguments, or unlisted file reads are rejected before execution and logged here."
            />
          </div>
        ) : (
          <div className="mt-3 overflow-x-auto">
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
      </div>
    </div>
  );
}
