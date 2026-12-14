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

const NAV_TABS: Array<{ key: PageKey; label: string }> = [
  { key: "chat", label: "Chat" },
  { key: "inspector", label: "Tool Inspector" },
  { key: "safety", label: "Safety" },
  { key: "doctor", label: "Doctor" },
  { key: "eval", label: "Eval" },
];

export function App() {
  const [activePage, setActivePage] = useState<PageKey>("chat");
  const [scenario, setScenario] = useState<string>("laptop_2slots_1populated");

  const scenariosQuery = useQuery({
    queryKey: ["scenarios"],
    queryFn: api.getScenarios,
  });

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <header className="border-b border-slate-800 bg-slate-900/80 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-2.5">
            <h1 className="text-base font-bold tracking-tight text-slate-100">
              Linux Hardware Assistant
            </h1>
            <Badge tone="green">127.0.0.1 local-only</Badge>
          </div>

          <div className="flex items-center gap-2">
            <label htmlFor="scenario-select" className="text-xs text-slate-400">
              Scenario:
            </label>
            <select
              id="scenario-select"
              value={scenario}
              onChange={(e) => setScenario(e.target.value)}
              className="rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-slate-100"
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

        <nav className="mx-auto flex max-w-6xl gap-1 overflow-x-auto px-4 pb-2">
          {NAV_TABS.map((tab) => {
            const active = activePage === tab.key;
            return (
              <button
                key={tab.key}
                type="button"
                onClick={() => setActivePage(tab.key)}
                className={`rounded-md px-3 py-1.5 text-xs font-medium transition ${
                  active
                    ? "bg-sky-600 text-white"
                    : "text-slate-300 hover:bg-slate-800 hover:text-white"
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </nav>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-6">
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
