import { AuthResponse, AuditLogEntry, UserProfile, UserRole } from "./types";

const API_BASE = import.meta.env.VITE_API_BASE || "http://127.0.0.1:8011/api";
const TOKEN_KEY = "topic11_auth_token";

let unauthorizedHandler: (() => void) | null = null;

export function setUnauthorizedHandler(fn: (() => void) | null) {
  unauthorizedHandler = fn;
}

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null) {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

async function apiFetch(path: string, init: RequestInit = {}, authRequired = true) {
  const headers = new Headers(init.headers || {});
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const token = getStoredToken();
  if (token && authRequired) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const r = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (r.status === 401 && authRequired && unauthorizedHandler) {
    unauthorizedHandler();
  }
  if (!r.ok) {
    const raw = await r.text().catch(() => "");
    let message = `API ${r.status} ${r.statusText}`;
    if (raw) {
      try {
        const parsed = JSON.parse(raw);
        if (parsed?.detail) message = `${r.status}: ${parsed.detail}`;
      } catch {
        message = `${r.status}: ${raw}`;
      }
    }
    throw new Error(message);
  }
  return r.json();
}

export async function loginUser(username: string, password: string): Promise<AuthResponse> {
  const res = await apiFetch(
    "/auth/login",
    { method: "POST", body: JSON.stringify({ username, password }) },
    false
  );
  setStoredToken(res.access_token);
  return res;
}

export async function registerUser(username: string, password: string): Promise<AuthResponse> {
  const res = await apiFetch(
    "/auth/register",
    { method: "POST", body: JSON.stringify({ username, password }) },
    false
  );
  setStoredToken(res.access_token);
  return res;
}

export async function fetchMe(): Promise<UserProfile> {
  return apiFetch("/auth/me");
}

export async function fetchUsers(): Promise<UserProfile[]> {
  return apiFetch("/auth/users");
}

export async function updateUserRole(userId: string, role: UserRole): Promise<UserProfile> {
  return apiFetch(`/auth/users/${userId}/role`, {
    method: "PATCH",
    body: JSON.stringify({ role }),
  });
}

export async function fetchAuditLogs(limit = 50): Promise<AuditLogEntry[]> {
  return apiFetch(`/auth/audit?limit=${limit}`);
}

export async function fetchWorkflowDef() {
  return apiFetch("/workflow/definition");
}

export async function startRun(payload: {
  run_id?: string;
  document_text?: string;
  auto_approve?: boolean;
  inject_notify_dead_letter?: boolean;
}) {
  return apiFetch("/runs", { method: "POST", body: JSON.stringify(payload) });
}

export async function fetchRuns() {
  return apiFetch("/runs");
}

export async function fetchRunDetails(runId: string) {
  return apiFetch(`/runs/${runId}`);
}

export async function approveStep(runId: string, stepId: string, approved = true) {
  return apiFetch(`/runs/${runId}/approve/${stepId}`, {
    method: "POST",
    body: JSON.stringify({ approved }),
  });
}

export async function resumeRun(runId: string) {
  return apiFetch(`/runs/${runId}/resume`, { method: "POST" });
}

export async function fetchLedger() {
  return apiFetch("/ledger");
}

export async function fetchEvents() {
  return apiFetch("/observability/events");
}

export async function fetchMetrics() {
  return apiFetch("/observability/metrics");
}
