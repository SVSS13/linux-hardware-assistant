import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "./api/client";
import { Badge } from "./components/Badge";
import { ChatPage } from "./pages/ChatPage";
import { DoctorPage } from "./pages/DoctorPage";
import { EvalPage } from "./pages/EvalPage";
import { SafetyPage } from "./pages/SafetyPage";
import { ToolInspectorPage } from "./pages/ToolInspectorPage";

type PageKey = "chat" | "inspector" | "safety" | "doctor" | "eval";

const NAV_TABS: Array<{ key: PageKey; label: string; subtitle: string }> = [
  { key: "chat", label: "Chat", subtitle: "Grounded Q&A + trace" },
  { key: "inspector", label: "Tool Inspector", subtitle: "Topology + envelopes" },
  { key: "safety", label: "Safety", subtitle: "Allow-lists + audit" },
  { key: "doctor", label: "Doctor", subtitle: "Host readiness" },
  { key: "eval", label: "Eval & Insights", subtitle: "Benchmarks + provenance" },
];

const VALID_TABS: ReadonlySet<PageKey> = new Set([
  "chat",
  "inspector",
  "safety",
  "doctor",
  "eval",
]);

function getInitialTab(): PageKey {
  const param = new URLSearchParams(window.location.search).get("tab") as PageKey | null;
  return param && VALID_TABS.has(param) ? param : "chat";
}

function getInitialScenario(): string {
  return new URLSearchParams(window.location.search).get("scenario") || "laptop_2slots_1populated";
}

export function App() {
  const [activePage, setActivePage] = useState<PageKey>(getInitialTab);
  const [scenario, setScenario] = useState<string>(getInitialScenario);

  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: api.getHealth,
    staleTime: 60_000,
  });

  const scenariosQuery = useQuery({
    queryKey: ["scenarios"],
    queryFn: api.getScenarios,
    staleTime: 300_000,
  });

  const activeScenarioObj = scenariosQuery.data?.find((s) => s.id === scenario);

  return (
    <div className="min-h-screen bg-[#090d14] text-slate-100">
      <header className="sticky top-0 z-20 border-b border-slate-800/90 bg-[#0b1019]/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-cyan-500/40 bg-cyan-950/50">
              <svg
                width="18"
                height="18"
                viewBox="0 0 24 24"
                fill="none"
                stroke="#22d3ee"
                strokeWidth="1.8"
                aria-hidden="true"
              >
                <rect x="6" y="6" width="12" height="12" rx="2" />
                <path d="M9 1v3M15 1v3M9 20v3M15 20v3M1 9h3M1 15h3M20 9h3M20 15h3" />
              </svg>
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-sm font-semibold tracking-tight text-slate-100 sm:text-base">
                  Linux Hardware Intelligence
                </h1>
                <Badge tone="green">
                  <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 status-dot-live" />
                  127.0.0.1 local-only
                </Badge>
                {healthQuery.data?.model && (
                  <Badge tone="cyan">{healthQuery.data.model}</Badge>
                )}
              </div>
              <p className="hidden text-[11px] text-slate-400 sm:block">
                Read-only hardware Q&amp;A, typed tool observability, and grounding verification
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor="scenario-select" className="text-xs font-medium text-slate-400">
              Target:
            </label>
            <select
              id="scenario-select"
              value={scenario}
              onChange={(e) => setScenario(e.target.value)}
              className="rounded-lg border border-slate-700/90 bg-slate-950 px-3 py-1.5 text-xs font-medium text-slate-100 hover:border-cyan-500/60"
            >
              {scenariosQuery.data ? (
                scenariosQuery.data.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))
              ) : (
                <>
                  <option value="laptop_2slots_1populated">laptop_2slots_1populated</option>
                  <option value="real">Real Machine (local host)</option>
                </>
              )}
            </select>
          </div>
        </div>

        <div className="border-t border-slate-800/70">
          <nav
            role="tablist"
            aria-label="Inspector sections"
            className="mx-auto flex max-w-7xl items-center gap-1 overflow-x-auto px-4 py-2 sm:px-6"
          >
            {NAV_TABS.map((tab) => {
              const active = activePage === tab.key;
              return (
                <button
                  key={tab.key}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => setActivePage(tab.key)}
                  className={`shrink-0 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                    active
                      ? "border border-cyan-500/50 bg-cyan-950/70 text-cyan-200"
                      : "border border-transparent text-slate-400 hover:bg-slate-800/70 hover:text-slate-100"
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
            {activeScenarioObj?.description && (
              <span className="ml-auto hidden truncate text-[11px] text-slate-500 lg:inline">
                {activeScenarioObj.description}
              </span>
            )}
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
        {activePage === "chat" && <ChatPage scenario={scenario} />}
        {activePage === "inspector" && <ToolInspectorPage scenario={scenario} />}
        {activePage === "safety" && <SafetyPage />}
        {activePage === "doctor" && <DoctorPage scenario={scenario} />}
        {activePage === "eval" && <EvalPage />}
      </main>
    </div>
  );
}

export default App;
