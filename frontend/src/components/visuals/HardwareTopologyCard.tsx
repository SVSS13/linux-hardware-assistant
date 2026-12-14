import { useQueries } from "@tanstack/react-query";
import { api } from "../../api/client";
import type { ToolEnvelope } from "../../api/types";
import { Badge } from "../Badge";
import { ErrorBox, LoadingBox } from "../StateBox";

interface CpuData {
  model_name?: string;
  architecture?: string;
  physical_cores?: number;
  logical_threads?: number;
  max_mhz?: number;
  features?: Record<string, boolean>;
}

interface MemorySlot {
  locator?: string;
  populated?: boolean;
  size_gb?: number;
  type?: string | null;
  speed_mts?: number | null;
  form_factor?: string | null;
}

interface MemoryData {
  meminfo?: {
    total_gib?: number;
    available_gib?: number;
    swap_total_gib?: number;
  };
  dmi_memory?: {
    total_slots?: number;
    populated_slots?: number;
    empty_slots?: number;
    installed_gb?: number;
    board_max_capacity_gb?: number | null;
    slots?: MemorySlot[];
  };
  upgrade_analysis?: {
    free_slots?: number | null;
    largest_stick_to_add_gb?: number | null;
    total_headroom_gb?: number | null;
    board_max_capacity_gb?: number | null;
    board_max_confidence?: string;
  };
}

interface GpuEntry {
  vendor?: string;
  model?: string;
  kind?: string;
  vram_mib?: number | null;
  vram_gib?: number | null;
  driver_version?: string | null;
}

interface GpuData {
  gpu_count?: number;
  is_hybrid?: boolean;
  gpus?: GpuEntry[];
}

interface DiskEntry {
  name?: string;
  model?: string | null;
  size_gb?: number | null;
  size_gib?: number | null;
  media_type?: string;
  is_nvme?: boolean;
  mountpoints?: string[];
}

interface StorageData {
  disk_count?: number;
  has_nvme?: boolean;
  disks?: DiskEntry[];
}

export default function HardwareTopologyCard({
  scenario,
  onSelectTool,
}: {
  scenario: string;
  onSelectTool?: (toolName: string) => void;
}) {
  const results = useQueries({
    queries: [
      {
        queryKey: ["inspect-tool", "get_cpu", scenario, ""],
        queryFn: () => api.inspectTool("get_cpu", scenario),
        staleTime: 60_000,
      },
      {
        queryKey: ["inspect-tool", "get_memory", scenario, ""],
        queryFn: () => api.inspectTool("get_memory", scenario),
        staleTime: 60_000,
      },
      {
        queryKey: ["inspect-tool", "get_gpu", scenario, ""],
        queryFn: () => api.inspectTool("get_gpu", scenario),
        staleTime: 60_000,
      },
      {
        queryKey: ["inspect-tool", "get_storage", scenario, ""],
        queryFn: () => api.inspectTool("get_storage", scenario),
        staleTime: 60_000,
      },
    ],
  });

  const isLoading = results.some((r) => r.isLoading);
  const firstError = results.find((r) => r.isError)?.error;

  if (isLoading) {
    return <LoadingBox label={`Building hardware topology from ${scenario} envelopes...`} />;
  }
  if (firstError) {
    return <ErrorBox message={firstError.message} />;
  }

  const cpuEnv = results[0].data?.envelope;
  const memEnv = results[1].data?.envelope;
  const gpuEnv = results[2].data?.envelope;
  const storageEnv = results[3].data?.envelope;

  const cpu = (cpuEnv?.data ?? {}) as CpuData;
  const mem = (memEnv?.data ?? {}) as MemoryData;
  const gpu = (gpuEnv?.data ?? {}) as GpuData;
  const storage = (storageEnv?.data ?? {}) as StorageData;

  return (
    <div className="iso-board-stage">
      <div className="iso-board-card surface-panel rounded-xl p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-3">
          <div>
            <div className="flex items-center gap-2">
              <h3 className="text-sm font-semibold text-slate-100">
                Hardware Topology Blueprint
              </h3>
              <Badge tone="cyan">{scenario}</Badge>
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              Rendered strictly from live backend envelopes (CPU, Memory, GPU, Storage). Missing or denied hardware is shown explicitly — never fabricated.
            </p>
          </div>
          <svg
            width="136"
            height="28"
            viewBox="0 0 136 28"
            className="hidden sm:block text-cyan-400/70"
            role="img"
            aria-label="System interconnect bus diagram"
          >
            <line x1="8" y1="14" x2="128" y2="14" stroke="currentColor" strokeWidth="1.5" strokeDasharray="3 3" />
            <circle cx="12" cy="14" r="4" fill="#0ea5e9" />
            <circle cx="50" cy="14" r="4" fill="#22d3ee" />
            <circle cx="88" cy="14" r="4" fill="#38bdf8" />
            <circle cx="124" cy="14" r="4" fill="#64748b" />
          </svg>
        </div>

        <div className="mt-4 grid gap-4 md:grid-cols-2">
          <CpuTile env={cpuEnv} data={cpu} onInspect={() => onSelectTool?.("get_cpu")} />
          <MemoryTile env={memEnv} data={mem} onInspect={() => onSelectTool?.("get_memory")} />
          <GpuTile env={gpuEnv} data={gpu} onInspect={() => onSelectTool?.("get_gpu")} />
          <StorageTile env={storageEnv} data={storage} onInspect={() => onSelectTool?.("get_storage")} />
        </div>
      </div>
    </div>
  );
}

function CpuTile({
  env,
  data,
  onInspect,
}: {
  env?: ToolEnvelope;
  data: CpuData;
  onInspect: () => void;
}) {
  const cores = data.physical_cores ?? 0;
  const visualCores = Math.min(Math.max(cores, 0), 16);
  const cols = visualCores <= 4 ? 2 : 4;
  const activeFeatures = Object.entries(data.features ?? {})
    .filter(([, enabled]) => Boolean(enabled))
    .map(([key]) => key.toUpperCase());

  return (
    <button
      type="button"
      onClick={onInspect}
      className="surface-subpanel group rounded-lg p-3.5 text-left transition hover:border-cyan-500/60"
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold uppercase tracking-wider text-cyan-300">
          CPU Package
        </span>
        <Badge tone={env?.status === "ok" ? "green" : "amber"}>
          {env?.status ?? "unknown"}
        </Badge>
      </div>

      <div className="mt-3 flex items-start gap-3">
        <svg
          width="68"
          height="68"
          viewBox="0 0 68 68"
          className="shrink-0"
          role="img"
          aria-label={`CPU die with ${cores} physical cores`}
        >
          {/* Die pins */}
          {[14, 24, 34, 44, 54].map((p) => (
            <g key={p} stroke="#334155" strokeWidth="2">
              <line x1={p} y1="2" x2={p} y2="8" />
              <line x1={p} y1="60" x2={p} y2="66" />
              <line x1="2" y1={p} x2="8" y2={p} />
              <line x1="60" y1={p} x2="66" y2={p} />
            </g>
          ))}
          <rect
            x="9"
            y="9"
            width="50"
            height="50"
            rx="6"
            fill="#0f172a"
            stroke="#38bdf8"
            strokeWidth="1.5"
          />
          {visualCores > 0 ? (
            Array.from({ length: visualCores }).map((_, idx) => {
              const row = Math.floor(idx / cols);
              const col = idx % cols;
              const cell = cols === 2 ? 16 : 8;
              const gap = cols === 2 ? 4 : 2.5;
              const x = 15 + col * (cell + gap);
              const y = 15 + row * (cell + gap);
              return (
                <rect
                  key={idx}
                  x={x}
                  y={y}
                  width={cell}
                  height={cell}
                  rx="1.5"
                  fill="#0891b2"
                  fillOpacity="0.85"
                />
              );
            })
          ) : (
            <text x="34" y="38" textAnchor="middle" fill="#64748b" fontSize="10">
              N/A
            </text>
          )}
        </svg>

        <div className="min-w-0 flex-1 space-y-1">
          <div className="truncate text-sm font-semibold text-slate-100">
            {data.model_name || "Unavailable"}
          </div>
          <div className="tabular-nums text-xs text-slate-300">
            {data.physical_cores ?? "—"} cores · {data.logical_threads ?? "—"} threads ·{" "}
            {data.architecture ?? "—"}
          </div>
          <div className="tabular-nums text-[11px] text-slate-400">
            Max clock: {data.max_mhz ? `${data.max_mhz} MHz` : "N/A"}
          </div>
          {activeFeatures.length > 0 && (
            <div className="flex flex-wrap gap-1 pt-1">
              {activeFeatures.map((f) => (
                <span
                  key={f}
                  className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-cyan-200"
                >
                  {f}
                </span>
              ))}
            </div>
          )}
        </div>
      </div>
    </button>
  );
}

function MemoryTile({
  env,
  data,
  onInspect,
}: {
  env?: ToolEnvelope;
  data: MemoryData;
  onInspect: () => void;
}) {
  const dmi = data.dmi_memory;
  const meminfo = data.meminfo;
  const slots = dmi?.slots ?? [];
  const totalGib = meminfo?.total_gib;
  const availGib = meminfo?.available_gib;
  const usedPct =
    totalGib && availGib != null && totalGib > 0
      ? Math.max(0, Math.min(100, Math.round(((totalGib - availGib) / totalGib) * 100)))
      : null;

  return (
    <button
      type="button"
      onClick={onInspect}
      className="surface-subpanel group rounded-lg p-3.5 text-left transition hover:border-cyan-500/60"
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold uppercase tracking-wider text-cyan-300">
          Memory &amp; DIMM Slots
        </span>
        <Badge tone={env?.status === "ok" ? "green" : "amber"}>
          {env?.status ?? "unknown"}
        </Badge>
      </div>

      <div className="mt-3 space-y-2.5">
        {slots.length > 0 ? (
          <div className="space-y-1.5">
            <div className="flex items-center justify-between text-xs text-slate-300">
              <span className="tabular-nums">
                {dmi?.installed_gb ?? "—"} GB installed ({dmi?.populated_slots ?? 0}/{dmi?.total_slots ?? slots.length} slots)
              </span>
              {dmi?.board_max_capacity_gb != null && (
                <span className="tabular-nums text-[11px] text-amber-300">
                  Max {dmi.board_max_capacity_gb} GB (low conf.)
                </span>
              )}
            </div>

            <div className="grid grid-cols-2 gap-1.5">
              {slots.slice(0, 4).map((slot, idx) => (
                <div
                  key={`${slot.locator ?? idx}-${idx}`}
                  className={`rounded border px-2 py-1.5 text-[11px] ${
                    slot.populated
                      ? "border-cyan-600/70 bg-cyan-950/40 text-cyan-100"
                      : "border-dashed border-slate-700 bg-slate-900/40 text-slate-400"
                  }`}
                >
                  <div className="flex items-center justify-between font-mono text-[10px]">
                    <span className="truncate">{slot.locator ?? `SLOT ${idx + 1}`}</span>
                    <span>{slot.populated ? `${slot.size_gb} GB` : "EMPTY"}</span>
                  </div>
                  <div className="mt-0.5 text-[10px] text-slate-400">
                    {slot.populated
                      ? `${slot.type ?? "RAM"}${slot.speed_mts ? ` · ${slot.speed_mts} MT/s` : ""}`
                      : data.upgrade_analysis?.largest_stick_to_add_gb
                        ? `Up to ${data.upgrade_analysis.largest_stick_to_add_gb} GB`
                        : "Available slot"}
                  </div>
                </div>
              ))}
            </div>
          </div>
        ) : (
          <div className="rounded border border-amber-800/60 bg-amber-950/25 px-2.5 py-2 text-[11px] text-amber-200">
            {env?.unknown_reasons?.includes("permission_denied")
              ? "DIMM slots locked (permission_denied on dmidecode). Showing /proc/meminfo only."
              : "SMBIOS/DMI slot topology unavailable on this target."}
          </div>
        )}

        {totalGib != null && (
          <div>
            <div className="flex justify-between tabular-nums text-[11px] text-slate-400">
              <span>OS Visible: {totalGib} GiB total</span>
              <span>{availGib != null ? `${availGib} GiB available` : "N/A"}</span>
            </div>
            {usedPct !== null && (
              <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                <div
                  className="h-full rounded-full bg-sky-500"
                  style={{ width: `${usedPct}%` }}
                />
              </div>
            )}
          </div>
        )}
      </div>
    </button>
  );
}

function GpuTile({
  env,
  data,
  onInspect,
}: {
  env?: ToolEnvelope;
  data: GpuData;
  onInspect: () => void;
}) {
  const gpus = data.gpus ?? [];
  return (
    <button
      type="button"
      onClick={onInspect}
      className="surface-subpanel group rounded-lg p-3.5 text-left transition hover:border-cyan-500/60"
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold uppercase tracking-wider text-cyan-300">
          Graphics Adapters ({gpus.length})
        </span>
        <div className="flex items-center gap-1.5">
          {data.is_hybrid && <Badge tone="blue">Hybrid iGPU + dGPU</Badge>}
          <Badge tone={env?.status === "ok" ? "green" : "amber"}>
            {env?.status ?? "unknown"}
          </Badge>
        </div>
      </div>

      <div className="mt-3 space-y-2">
        {gpus.length === 0 ? (
          <div className="text-xs text-slate-400">No graphics adapters reported.</div>
        ) : (
          gpus.map((g, idx) => {
            const isDiscrete = g.kind === "dGPU";
            return (
              <div
                key={`${g.model ?? idx}-${idx}`}
                className="flex items-center gap-3 rounded border border-slate-800 bg-slate-900/70 p-2"
              >
                <svg
                  width="42"
                  height="30"
                  viewBox="0 0 42 30"
                  className="shrink-0"
                  role="img"
                  aria-label={`${g.kind ?? "GPU"} icon`}
                >
                  <rect
                    x="2"
                    y="4"
                    width="38"
                    height="22"
                    rx="3"
                    fill={isDiscrete ? "#0c2d48" : "#111827"}
                    stroke={isDiscrete ? "#22d3ee" : "#64748b"}
                    strokeWidth="1.4"
                  />
                  <circle cx="13" cy="15" r="5" fill="none" stroke={isDiscrete ? "#38bdf8" : "#64748b"} strokeWidth="1.2" />
                  <circle cx="29" cy="15" r="5" fill="none" stroke={isDiscrete ? "#38bdf8" : "#64748b"} strokeWidth="1.2" />
                </svg>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-1.5">
                    <span className="truncate text-xs font-semibold text-slate-100">
                      {g.model ?? "Unknown GPU"}
                    </span>
                    <Badge tone={isDiscrete ? "cyan" : "slate"}>{g.kind ?? "GPU"}</Badge>
                  </div>
                  <div className="mt-0.5 tabular-nums text-[11px] text-slate-400">
                    {g.vendor ?? "Unknown vendor"}
                    {g.vram_mib != null ? ` · ${g.vram_mib} MiB VRAM` : " · Shared / N/A VRAM"}
                    {g.driver_version ? ` · Driver ${g.driver_version}` : ""}
                  </div>
                </div>
              </div>
            );
          })
        )}
      </div>
    </button>
  );
}

function StorageTile({
  env,
  data,
  onInspect,
}: {
  env?: ToolEnvelope;
  data: StorageData;
  onInspect: () => void;
}) {
  const disks = data.disks ?? [];
  return (
    <button
      type="button"
      onClick={onInspect}
      className="surface-subpanel group rounded-lg p-3.5 text-left transition hover:border-cyan-500/60"
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold uppercase tracking-wider text-cyan-300">
          Storage Devices ({disks.length})
        </span>
        <div className="flex items-center gap-1.5">
          {data.has_nvme && <Badge tone="cyan">NVMe present</Badge>}
          <Badge tone={env?.status === "ok" ? "green" : "amber"}>
            {env?.status ?? "unknown"}
          </Badge>
        </div>
      </div>

      <div className="mt-3 space-y-2">
        {disks.length === 0 ? (
          <div className="text-xs text-slate-400">No block storage devices reported.</div>
        ) : (
          disks.map((d, idx) => (
            <div
              key={`${d.name ?? idx}-${idx}`}
              className="flex items-center gap-3 rounded border border-slate-800 bg-slate-900/70 p-2"
            >
              <svg
                width="42"
                height="26"
                viewBox="0 0 42 26"
                className="shrink-0"
                role="img"
                aria-label={`${d.media_type ?? "Disk"} icon`}
              >
                {d.is_nvme ? (
                  <>
                    <rect x="3" y="6" width="36" height="14" rx="2" fill="#083344" stroke="#22d3ee" strokeWidth="1.3" />
                    <rect x="7" y="9" width="8" height="8" rx="1" fill="#0e7490" />
                    <rect x="18" y="9" width="8" height="8" rx="1" fill="#0e7490" />
                    <line x1="36" y1="8" x2="36" y2="18" stroke="#f59e0b" strokeWidth="2" />
                  </>
                ) : d.media_type === "HDD" ? (
                  <>
                    <rect x="5" y="3" width="32" height="20" rx="2" fill="#1e293b" stroke="#94a3b8" strokeWidth="1.3" />
                    <circle cx="21" cy="13" r="6" fill="none" stroke="#94a3b8" strokeWidth="1.3" />
                    <circle cx="21" cy="13" r="2" fill="#94a3b8" />
                  </>
                ) : (
                  <>
                    <rect x="4" y="4" width="34" height="18" rx="2.5" fill="#172554" stroke="#38bdf8" strokeWidth="1.3" />
                    <line x1="9" y1="13" x2="33" y2="13" stroke="#38bdf8" strokeWidth="1.2" strokeDasharray="3 2" />
                  </>
                )}
              </svg>
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-1.5">
                  <span className="font-mono text-xs font-semibold text-slate-100">
                    {d.name ?? "disk"}
                  </span>
                  <Badge tone={d.is_nvme ? "cyan" : "slate"}>{d.media_type ?? "Disk"}</Badge>
                  <span className="ml-auto tabular-nums font-mono text-[11px] text-slate-300">
                    {d.size_gb != null ? `${d.size_gb} GB` : "N/A"}
                  </span>
                </div>
                <div className="mt-0.5 truncate text-[11px] text-slate-400">
                  {d.model || "Model unspecified"}
                  {d.mountpoints && d.mountpoints.length > 0
                    ? ` · ${d.mountpoints.join(", ")}`
                    : ""}
                </div>
              </div>
            </div>
          ))
        )}
      </div>
    </button>
  );
}
