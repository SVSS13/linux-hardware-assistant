import type { ChatResponse } from "../../api/types";

export function PipelineTraceVisual({ turn }: { turn: ChatResponse }) {
  const gateStatus = turn.flags.read_only_refusal
    ? "Refused (read-only)"
    : turn.flags.out_of_scope
      ? "Out of scope"
      : turn.blocked_attempts.length > 0
        ? `${turn.blocked_attempts.length} blocked`
        : "Allow-list OK";

  const gateTone =
    turn.flags.read_only_refusal || turn.blocked_attempts.length > 0
      ? "#f59e0b"
      : "#10b981";

  const toolSummary =
    turn.tool_trace.length === 0
      ? "0 tools"
      : turn.tool_trace.map((t) => t.tool.replace(/^get_/, "")).join(", ");

  const verifierStatus = turn.flags.read_only_refusal || turn.flags.out_of_scope
    ? "Bypassed (policy)"
    : turn.flags.truncated_thinking
      ? "Truncated thought"
      : turn.verification.passed
        ? turn.verification.regenerated
          ? "Verified (regen)"
          : `Verified (${turn.verification.claims_checked})`
        : `${turn.verification.mismatches.length} mismatch`;

  const verifierTone =
    turn.flags.truncated_thinking || !turn.verification.passed
      ? "#f59e0b"
      : "#10b981";

  const outputLabel = turn.flags.answered_from_raw_facts
    ? "Raw-facts fallback"
    : turn.flags.read_only_refusal
      ? "Policy refusal"
      : turn.flags.out_of_scope
        ? "Abstention"
        : "Grounded LLM";

  const nodes = [
    { x: 10, title: "1. Safety Gate", sub: gateStatus, color: gateTone },
    {
      x: 190,
      title: "2. Typed Tools",
      sub: toolSummary.length > 22 ? toolSummary.slice(0, 21) + "…" : toolSummary,
      color: turn.tool_trace.length > 0 ? "#22d3ee" : "#64748b",
    },
    { x: 370, title: "3. Verifier", sub: verifierStatus, color: verifierTone },
    {
      x: 550,
      title: "4. Output",
      sub: outputLabel,
      color: turn.flags.answered_from_raw_facts ? "#f59e0b" : "#38bdf8",
    },
  ];

  return (
    <div className="overflow-x-auto rounded-lg border border-slate-800/90 bg-slate-950/70 p-2">
      <svg
        viewBox="0 0 720 62"
        className="h-14 w-full min-w-[560px]"
        role="img"
        aria-label={`Pipeline trace: ${gateStatus} to ${toolSummary} to ${verifierStatus} to ${outputLabel}`}
      >
        {[170, 350, 530].map((x) => (
          <g key={x}>
            <line x1={x} y1="31" x2={x + 18} y2="31" stroke="#475569" strokeWidth="1.5" />
            <polygon points={`${x + 18},27 ${x + 24},31 ${x + 18},35`} fill="#475569" />
          </g>
        ))}

        {nodes.map((n) => (
          <g key={n.title}>
            <rect
              x={n.x}
              y="8"
              width="160"
              height="46"
              rx="7"
              fill="#0f172a"
              stroke={n.color}
              strokeOpacity="0.65"
              strokeWidth="1.2"
            />
            <circle cx={n.x + 13} cy="22" r="3.5" fill={n.color} />
            <text x={n.x + 22} y="25" fill="#cbd5e1" fontSize="10.5" fontWeight="600">
              {n.title}
            </text>
            <text x={n.x + 12} y="43" fill="#94a3b8" fontSize="10" fontFamily="ui-monospace, monospace">
              {n.sub}
            </text>
          </g>
        ))}
      </svg>
    </div>
  );
}
