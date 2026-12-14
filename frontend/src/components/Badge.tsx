import type { ReactNode } from "react";

export type BadgeTone = "green" | "amber" | "red" | "cyan" | "blue" | "slate";

const TONE_CLASSES: Record<BadgeTone, string> = {
  green: "bg-emerald-950/80 text-emerald-300 border-emerald-700/60",
  amber: "bg-amber-950/80 text-amber-300 border-amber-700/60",
  red: "bg-rose-950/80 text-rose-300 border-rose-700/60",
  cyan: "bg-cyan-950/80 text-cyan-300 border-cyan-700/60",
  blue: "bg-sky-950/80 text-sky-300 border-sky-700/60",
  slate: "bg-slate-800/80 text-slate-300 border-slate-700/80",
};

export function Badge({
  tone = "slate",
  children,
}: {
  tone?: BadgeTone;
  children: ReactNode;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium tracking-wide ${TONE_CLASSES[tone]}`}
    >
      {children}
    </span>
  );
}
