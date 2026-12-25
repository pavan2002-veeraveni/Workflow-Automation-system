export interface StepDef {
  id: string;
  depends_on: string[];
  retries: number;
  requires_approval: boolean;
  step_type: "rule" | "agent" | "hitl";
  has_compensation: boolean;
  description: string;
}

export interface StepState {
  run_id: string;
  step: string;
  status: string;
  output: Record<string, unknown>;
  attempts: number;
  duration_ms: number;
  idempotency_key?: string | null;
}

export interface WorkflowEvent {
  run_id: string;
  step: string;
  status: string;
  attempt: number;
  duration_ms: number;
  idempotency_key?: string | null;
  timestamp: string;
  metadata?: Record<string, unknown>;
}

export interface RunDetails {
  run_id: string;
  workflow_name: string;
  status: string;
  created_at: string;
  updated_at: string;
  steps: Record<string, StepState>;
  events: WorkflowEvent[];
}

export interface SideEffectRecord {
  idempotency_key: string;
  run_id: string;
  step: string;
  result: Record<string, unknown>;
  compensated: boolean;
  compensation_result?: Record<string, unknown> | null;
  created_at: string;
}

export interface ReliabilityMetric {
  step: string;
  total_runs: number;
  success_count: number;
  dead_letter_count: number;
  success_rate_pct: number;
  mean_attempts: number;
  p95_duration_ms: number;
}
