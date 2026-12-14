import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { Badge } from "../components/Badge";
import { SectionCard } from "../components/SectionCard";
import { EmptyBox, ErrorBox, LoadingBox } from "../components/StateBox";

export function DoctorPage({ scenario }: { scenario: string }) {
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["doctor", scenario],
    queryFn: () => api.getDoctor(scenario),
  });

  if (isLoading) return <LoadingBox label="Running host & environment diagnostics..." />;
  if (isError) return <ErrorBox message={error.message} onRetry={() => refetch()} />;
  if (!data) return <EmptyBox title="No diagnostics" detail="Doctor returned no data." />;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold tracking-tight text-slate-100">System Doctor</h2>
          <p className="text-xs text-slate-400">
            Target: <span className="font-mono text-cyan-300">{data.mode}</span> · Verifies Linux binaries, root-only data readiness, loopback guard, and Ollama health.
          </p>
        </div>
        <button
          type="button"
          onClick={() => refetch()}
          className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
        >
          Re-check
        </button>
      </div>

      <div className="grid gap-3 sm:grid-cols-3">
        <div className="surface-panel rounded-xl p-3.5">
          <div className="text-[11px] uppercase tracking-wider text-slate-400">
            Root-Only Data (dmidecode)
          </div>
          <div className="mt-2">
            <Badge
              tone={
                data.root_data.status === "ok" || data.root_data.status === "snapshot"
                  ? "green"
                  : "amber"
              }
            >
              {data.root_data.status}
            </Badge>
          </div>
          <div className="mt-1.5 font-mono text-[11px] text-slate-400">
            {data.root_data.command}
          </div>
        </div>

        <div className="surface-panel rounded-xl p-3.5">
          <div className="text-[11px] uppercase tracking-wider text-slate-400">Loopback Guard</div>
          <div className="mt-2">
            <Badge tone={data.loopback.is_loopback ? "green" : "red"}>
              {data.loopback.guard_status}
            </Badge>
          </div>
          <div className="mt-1.5 font-mono text-[11px] text-slate-400">{data.loopback.host}</div>
        </div>

        <div className="surface-panel rounded-xl p-3.5">
          <div className="text-[11px] uppercase tracking-wider text-slate-400">Local Ollama</div>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            {!data.ollama.checked ? (
              <Badge tone="slate">skipped (fixture)</Badge>
            ) : data.ollama.reachable ? (
              <Badge tone="green">reachable</Badge>
            ) : (
              <Badge tone="red">unreachable</Badge>
            )}
            <span className="font-mono text-xs text-slate-300">{data.ollama.configured_model}</span>
          </div>
          {data.ollama.error && (
            <div className="mt-1.5 text-[11px] text-rose-300">{data.ollama.error}</div>
          )}
        </div>
      </div>

      <SectionCard
        title="Linux Inspection Binaries"
        subtitle="Missing binaries automatically trigger /proc and /sys fallback chains where supported."
      >
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th className="py-2 pr-3">Binary</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2 pr-3">Root</th>
                <th className="py-2">Purpose</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {data.tools.map((t) => (
                <tr key={t.binary}>
                  <td className="py-2 pr-3 font-mono text-cyan-300">{t.binary}</td>
                  <td className="py-2 pr-3">
                    <Badge tone={t.available ? "green" : "amber"}>
                      {t.available ? "installed" : "missing"}
                    </Badge>
                  </td>
                  <td className="py-2 pr-3 text-slate-300">
                    {t.requires_sudo ? "sudo -n" : "no"}
                  </td>
                  <td className="py-2 text-slate-300">{t.purpose}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </SectionCard>

      <SectionCard title="Recommended Next Steps">
        {data.next_steps.length === 0 ? (
          <p className="text-xs text-emerald-300">All environment checks passed cleanly.</p>
        ) : (
          <ul className="space-y-1.5 text-xs text-amber-200">
            {data.next_steps.map((step, i) => (
              <li key={i}>• {step}</li>
            ))}
          </ul>
        )}
      </SectionCard>
    </div>
  );
}
