export function LoadingBox({ label = "Loading..." }: { label?: string }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="surface-panel rounded-xl p-6 text-sm text-slate-300"
    >
      <div className="flex items-center gap-3">
        <span className="h-2.5 w-2.5 rounded-full bg-cyan-400 status-dot-live" />
        <span>{label}</span>
      </div>
      <div className="mt-4 grid gap-2 sm:grid-cols-3">
        <div className="h-3 rounded bg-slate-800/80" />
        <div className="h-3 rounded bg-slate-800/60" />
        <div className="h-3 rounded bg-slate-800/40" />
      </div>
    </div>
  );
}

export function ErrorBox({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="rounded-xl border border-rose-800/70 bg-rose-950/40 p-4 text-sm text-rose-200"
    >
      <div className="font-semibold">Unable to load data</div>
      <p className="mt-1 text-xs text-rose-300">{message}</p>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="mt-3 rounded-md border border-rose-700 bg-rose-900/60 px-3 py-1.5 text-xs font-medium text-rose-100 hover:bg-rose-800"
        >
          Retry
        </button>
      )}
    </div>
  );
}

export function EmptyBox({
  title,
  detail,
}: {
  title: string;
  detail: string;
}) {
  return (
    <div className="rounded-xl border border-dashed border-slate-700/80 bg-slate-900/40 p-6 text-center">
      <div className="text-sm font-medium text-slate-200">{title}</div>
      <p className="mt-1 text-xs text-slate-400">{detail}</p>
    </div>
  );
}
