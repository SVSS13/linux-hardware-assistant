import type {
  ChatResponse,
  DoctorResponse,
  EvalArchiveResponse,
  EvalLatestResponse,
  HealthResponse,
  HeldoutResponse,
  SafetyResponse,
  ScenarioItem,
  ToolCatalogItem,
  ToolInspectionResponse,
} from "./types";

const API_BASE = import.meta.env.VITE_API_BASE || "/api";

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = (await res.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // keep status string
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

function scenarioQuery(scenario: string): string {
  return scenario && scenario !== "real"
    ? `?scenario=${encodeURIComponent(scenario)}`
    : "";
}

export const api = {
  getHealth: () => fetchJson<HealthResponse>("/health"),

  getScenarios: () =>
    fetchJson<{ scenarios: ScenarioItem[] }>("/scenarios").then((r) => r.scenarios),

  getTools: () =>
    fetchJson<{ tools: ToolCatalogItem[] }>("/tools").then((r) => r.tools),

  inspectTool: (toolName: string, scenario: string, bus?: string) => {
    const params = new URLSearchParams();
    if (scenario && scenario !== "real") params.set("scenario", scenario);
    if (bus) params.set("bus", bus);
    const qs = params.toString();
    return fetchJson<ToolInspectionResponse>(
      `/tools/${encodeURIComponent(toolName)}${qs ? `?${qs}` : ""}`
    );
  },

  getSafety: () => fetchJson<SafetyResponse>("/safety"),

  getDoctor: (scenario: string) =>
    fetchJson<DoctorResponse>(`/doctor${scenarioQuery(scenario)}`),

  getEvalLatest: () => fetchJson<EvalLatestResponse>("/eval/latest"),

  getEvalHeldout: () => fetchJson<HeldoutResponse>("/eval/heldout"),

  getEvalArchive: () => fetchJson<EvalArchiveResponse>("/eval/archive"),

  postChat: (payload: {
    question: string;
    scenario: string;
    session_id: string;
    reset?: boolean;
  }) =>
    fetchJson<ChatResponse>("/chat", {
      method: "POST",
      body: JSON.stringify({
        question: payload.question,
        scenario: payload.scenario === "real" ? null : payload.scenario,
        session_id: payload.session_id,
        reset: payload.reset ?? false,
      }),
    }),
};
