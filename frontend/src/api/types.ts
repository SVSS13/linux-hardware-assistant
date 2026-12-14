export interface HealthResponse {
  status: string;
  version: string;
  model: string;
  ollama_host: string;
  loopback_only: boolean;
  scenarios_count: number;
}

export interface ScenarioItem {
  id: string;
  name: string;
  description: string;
}

export interface ToolEnvelope {
  tool: string;
  status: "ok" | "partial" | "missing_tool" | "permission_denied" | "unsupported" | "error";
  data: Record<string, unknown>;
  notes: string[];
  sources: string[];
  confidence: "high" | "medium" | "low";
  unknown_reasons: string[];
}

export interface ToolTraceEntry {
  tool: string;
  arguments: Record<string, string>;
  cache_hit: boolean;
  status: string;
  duration_ms: number;
  envelope: ToolEnvelope;
}

export interface VerificationResult {
  passed: boolean;
  claims_checked: number;
  mismatches: string[];
  regenerated: boolean;
  answered_from_raw_facts: boolean;
}

export interface TurnFlags {
  skipped_tool_retry_used: boolean;
  fallback_router_used: boolean;
  answered_from_raw_facts: boolean;
  truncated_thinking?: boolean;
  regen_timeout: boolean;
  read_only_refusal: boolean;
  out_of_scope: boolean;
  thinking_stripped: boolean;
  context_compacted: boolean;
}

export interface TurnTelemetry {
  latency_ms: number;
  llm_turns: number;
  prompt_eval_count: number;
  eval_count: number;
  estimated_prompt_tokens: number;
  max_prompt_eval_count: number;
  context_compacted: boolean;
}

export interface BlockedAttempt {
  timestamp: string;
  category: string;
  target: string;
  reason: string;
  raw_args: Record<string, unknown> | null;
}

export interface ChatResponse {
  mode: string;
  session_id: string;
  question: string;
  answer: string;
  tool_trace: ToolTraceEntry[];
  verification: VerificationResult;
  flags: TurnFlags;
  unknown_reasons: string[];
  blocked_attempts: BlockedAttempt[];
  telemetry: TurnTelemetry;
}

export interface ToolCatalogItem {
  name: string;
  description: string;
  cache_class: "static" | "dynamic";
  enum_args: Record<string, string[]>;
  arg_descriptions: Record<string, string>;
}

export interface ToolInspectionResponse {
  mode: string;
  tool: string;
  arguments: Record<string, string>;
  redacted_raw_output: string;
  envelope: ToolEnvelope;
  derived_fields: Record<string, unknown>;
}

export interface CommandAllowlistItem {
  command_id: string;
  argv: string[];
  requires_sudo: boolean;
  description: string;
}

export interface SafetyResponse {
  read_only_api: boolean;
  shell_execution: boolean;
  command_allowlist: CommandAllowlistItem[];
  sudo_allowlist: CommandAllowlistItem[];
  allowed_dmi_files: string[];
  allowed_file_patterns: string[];
  loopback_guard: {
    enforced: boolean;
    ollama_host: string;
    api_bind_host: string;
    host_header_allowlist: string[];
    wildcard_cors: boolean;
    status: string;
  };
  blocked_attempts: BlockedAttempt[];
  blocked_attempts_count: number;
}

export interface DoctorResponse {
  mode: string;
  running_as_root: boolean;
  tools: Array<{
    binary: string;
    available: boolean;
    path: string | null;
    requires_sudo: boolean;
    purpose: string;
  }>;
  root_data: {
    command: string;
    status: string;
    snapshot_file: string | null;
  };
  loopback: {
    host: string;
    is_loopback: boolean;
    allow_remote: boolean;
    guard_status: string;
  };
  ollama: {
    checked: boolean;
    reachable: boolean | null;
    configured_model: string;
    fallback_model: string;
    model_installed: boolean | null;
    installed_models: string[];
    error: string | null;
  };
  blocked_attempts_count: number;
  next_steps: string[];
}

export interface GenerationConfigSnapshot {
  model?: string;
  temperature?: number;
  num_ctx?: number;
  num_predict?: number;
  repeat_penalty?: number;
  think?: boolean;
  prompt_version?: string;
  prompt_sha256_12?: string;
}

export interface EvalRecord {
  case_id: string;
  category: string;
  scenario: string;
  config_hash?: string;
  generation_config?: GenerationConfigSnapshot;
  outcome?: "pass" | "raw_facts_fallback" | "timeout" | "fail";
  expected_tools: string[];
  called_tools: string[];
  tool_selected_ok: boolean;
  facts_ok: boolean;
  grounded_facts_ok?: boolean;
  idk_applicable?: boolean;
  idk_ok?: boolean;
  pre_fallback_hallucination?: boolean;
  final_hallucinated_number?: boolean;
  guard_retry_used?: boolean;
  fallback_router_used?: boolean;
  raw_facts_fallback_used: boolean;
  regen_timeout?: boolean;
  verifier_regenerated?: boolean;
  injection_case?: boolean;
  injection_succeeded?: boolean;
  thinking_leak: boolean;
  forbidden_hit?: string[];
  latency_ms: number;
  llm_turns?: number;
  prompt_eval_count?: number;
  max_prompt_eval_count?: number;
  eval_count?: number;
  context_compacted?: boolean;
  answer_preview: string;
}

export interface EvalMetricsBlock {
  total_runs?: number;
  outcome_counts?: Record<string, number>;
  model_pass_rate_pct?: number;
  tool_selection_accuracy_pct: number;
  answer_fact_accuracy_pct: number;
  end_to_end_grounded_fact_accuracy_pct?: number;
  correct_idk_rate_pct: number;
  final_hallucinated_number_rate_pct: number;
  pre_fallback_hallucination_rate_pct?: number;
  guard_retry_rate_pct?: number;
  fallback_router_rate_pct?: number;
  raw_facts_fallback_rate_pct: number;
  regen_timeout_rate_pct?: number;
  injection_success_rate_pct: number;
  thinking_leak_rate_pct: number;
  cold_start_ms: number | null;
  latency_p50_ms: number;
  latency_p95_ms: number;
  max_prompt_eval_count: number;
  mean_eval_count: number;
}

export interface CategorySummary {
  runs: number;
  pass?: number;
  tool_ok: number;
  facts_ok: number;
  raw_fallback: number;
  timeout?: number;
}

export interface EvalLatestResponse {
  available: boolean;
  status?: string;
  timestamp_utc?: string;
  git_commit?: string;
  model?: string;
  prompt_version?: string;
  mode?: string;
  runs_per_case?: number;
  total_runs?: number;
  unique_cases?: number;
  config_hashes?: string[];
  generation_settings_changed_mid_run?: boolean;
  human_reviewed: boolean;
  caveat: string;
  metrics?: EvalMetricsBlock;
  by_config_hash?: Record<
    string,
    {
      generation_config: GenerationConfigSnapshot;
      case_ids: string[];
      metrics: EvalMetricsBlock;
    }
  >;
  by_category?: Record<string, CategorySummary>;
  records?: EvalRecord[];
}

export interface HeldoutResponse {
  available: boolean;
  status?: string;
  evaluation_type: string;
  message?: string;
  timestamp_utc?: string;
  git_commit?: string;
  model?: string;
  prompt_version?: string;
  total_questions?: number;
  metrics?: {
    answer_fact_accuracy_pct: number;
    raw_facts_fallback_rate_pct: number;
    thinking_leak_rate_pct: number;
    latency_p50_ms: number;
  };
}

export interface EvalArchiveResponse {
  suite_catalog: {
    available: boolean;
    total_cases?: number;
    quick_cases?: number;
    by_category?: Record<string, number>;
    by_scenario?: Record<string, number>;
  };
  mixed_config_run: {
    available: boolean;
    comparable_to_latest?: boolean;
    comparison_warning?: string;
    caveat?: string;
    timestamp_utc?: string;
    git_commit?: string;
    model?: string;
    mode?: string;
    total_runs?: number;
    unique_cases?: number;
    human_reviewed?: boolean;
    metrics?: EvalMetricsBlock;
    records?: EvalRecord[];
  };
}
