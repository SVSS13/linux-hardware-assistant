export function LoadingBox({ label = "Loading..." }: { label?: string }) {
  return (
    <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-6 text-sm text-slate-300">
      {label}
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
    <div className="rounded-lg border border-rose-800/70 bg-rose-950/40 p-4 text-sm text-rose-200">
      <div className="font-semibold">Request failed</div>
      <p className="mt-1 text-rose-300">{message}</p>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="mt-3 rounded border border-rose-700 bg-rose-900/60 px-3 py-1 text-xs font-medium text-rose-100 hover:bg-rose-800"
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
    <div className="rounded-lg border border-dashed border-slate-700 bg-slate-900/40 p-6 text-center">
      <div className="text-sm font-medium text-slate-200">{title}</div>
      <p className="mt-1 text-xs text-slate-400">{detail}</p>
    </div>
  );
}
