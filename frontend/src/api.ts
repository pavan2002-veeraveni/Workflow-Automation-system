const API_BASE = import.meta.env.VITE_API_BASE || "http://127.0.0.1:8011/api";

async function parseJsonOrThrow(r: Response) {
  if (!r.ok) {
    const text = await r.text().catch(() => "");
    throw new Error(`API ${r.status} ${r.statusText} (${r.url})${text ? `: ${text}` : ""}`);
  }
  return r.json();
}

export async function fetchWorkflowDef() {
  const r = await fetch(`${API_BASE}/workflow/definition`);
  return parseJsonOrThrow(r);
}

export async function startRun(payload: {
  run_id?: string;
  document_text?: string;
  auto_approve?: boolean;
  inject_notify_dead_letter?: boolean;
}) {
  const r = await fetch(`${API_BASE}/runs`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow(r);
}

export async function fetchRuns() {
  const r = await fetch(`${API_BASE}/runs`);
  return parseJsonOrThrow(r);
}

export async function fetchRunDetails(runId: string) {
  const r = await fetch(`${API_BASE}/runs/${runId}`);
  return parseJsonOrThrow(r);
}

export async function approveStep(runId: string, stepId: string, approved = true) {
  const r = await fetch(`${API_BASE}/runs/${runId}/approve/${stepId}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ approved, approved_by: "dashboard_operator" }),
  });
  return parseJsonOrThrow(r);
}

export async function resumeRun(runId: string) {
  const r = await fetch(`${API_BASE}/runs/${runId}/resume`, { method: "POST" });
  return parseJsonOrThrow(r);
}

export async function fetchLedger() {
  const r = await fetch(`${API_BASE}/ledger`);
  return parseJsonOrThrow(r);
}

export async function fetchEvents() {
  const r = await fetch(`${API_BASE}/observability/events`);
  return parseJsonOrThrow(r);
}

export async function fetchMetrics() {
  const r = await fetch(`${API_BASE}/observability/metrics`);
  return parseJsonOrThrow(r);
}
