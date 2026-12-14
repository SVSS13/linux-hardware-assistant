import type { ReactNode } from "react";

type Tone = "green" | "amber" | "red" | "blue" | "slate";

const TONE_CLASSES: Record<Tone, string> = {
  green: "bg-emerald-950 text-emerald-300 border-emerald-700/60",
  amber: "bg-amber-950 text-amber-300 border-amber-700/60",
  red: "bg-rose-950 text-rose-300 border-rose-700/60",
  blue: "bg-sky-950 text-sky-300 border-sky-700/60",
  slate: "bg-slate-800 text-slate-300 border-slate-700",
};

export function Badge({
  tone = "slate",
  children,
}: {
  tone?: Tone;
  children: ReactNode;
}) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${TONE_CLASSES[tone]}`}
    >
      {children}
    </span>
  );
}
