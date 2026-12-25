import React, { useCallback, useEffect, useState } from "react";
import {
  approveStep,
  fetchAuditLogs,
  fetchEvents,
  fetchLedger,
  fetchMe,
  fetchMetrics,
  fetchUsers,
  fetchWorkflowDef,
  getStoredToken,
  resumeRun,
  setStoredToken,
  setUnauthorizedHandler,
  startRun,
  updateUserRole,
} from "./api";
import { AdminPanel } from "./components/AdminPanel";
import { ApprovalPanel } from "./components/ApprovalPanel";
import { AuthPanel } from "./components/AuthPanel";
import { ChaosControls } from "./components/ChaosControls";
import { DagVisualizer } from "./components/DagVisualizer";
import { ObservabilityDashboard } from "./components/ObservabilityDashboard";
import {
  AuditLogEntry,
  ReliabilityMetric,
  RunDetails,
  SideEffectRecord,
  StepDef,
  UserProfile,
  UserRole,
  WorkflowEvent,
} from "./types";

const ROLE_BADGE_COLORS: Record<UserRole, string> = {
  admin: "bg-rose-500/20 text-rose-300 border-rose-500/40",
  approver: "bg-amber-500/20 text-amber-300 border-amber-500/40",
  operator: "bg-sky-500/20 text-sky-300 border-sky-500/40",
  viewer: "bg-slate-700/40 text-slate-300 border-slate-600/50",
};

export default function App() {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [checkingAuth, setCheckingAuth] = useState<boolean>(Boolean(getStoredToken()));
  const [defs, setDefs] = useState<StepDef[]>([]);
  const [activeRun, setActiveRun] = useState<RunDetails | null>(null);
  const [metrics, setMetrics] = useState<ReliabilityMetric[]>([]);
  const [ledger, setLedger] = useState<SideEffectRecord[]>([]);
  const [events, setEvents] = useState<WorkflowEvent[]>([]);
  const [users, setUsers] = useState<UserProfile[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);
  const [error, setError] = useState<string | null>(null);

  const handleLogout = useCallback(() => {
    setStoredToken(null);
    setUser(null);
    setActiveRun(null);
    setUsers([]);
    setAuditLogs([]);
    setError(null);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(handleLogout);
    return () => setUnauthorizedHandler(null);
  }, [handleLogout]);

  useEffect(() => {
    if (!getStoredToken()) {
      setCheckingAuth(false);
      return;
    }
    fetchMe()
      .then(setUser)
      .catch(() => setStoredToken(null))
      .finally(() => setCheckingAuth(false));
  }, []);

  const hasPerm = useCallback(
    (perm: string) => Boolean(user?.permissions?.includes(perm)),
    [user]
  );

  const refreshObs = useCallback(async () => {
    if (!user) return;
    const [m, l, e] = await Promise.all([fetchMetrics(), fetchLedger(), fetchEvents()]);
    setMetrics(Array.isArray(m) ? m : []);
    setLedger(Array.isArray(l) ? l : []);
    setEvents(Array.isArray(e) ? e : []);
    if (user.permissions.includes("users:manage")) {
      const [u, a] = await Promise.all([fetchUsers(), fetchAuditLogs(50)]);
      setUsers(Array.isArray(u) ? u : []);
      setAuditLogs(Array.isArray(a) ? a : []);
    }
  }, [user]);

  useEffect(() => {
    if (!user) return;
    Promise.all([fetchWorkflowDef().then((d) => setDefs(Array.isArray(d) ? d : [])), refreshObs()])
      .then(() => setError(null))
      .catch((err) => setError(err instanceof Error ? err.message : String(err)));
  }, [user, refreshObs]);

  if (checkingAuth) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-slate-400">
        Verifying session...
      </div>
    );
  }

  if (!user) {
    return <AuthPanel onAuthenticated={setUser} />;
  }

  const handleStartNormal = async () => {
    try {
      setError(null);
      const res = await startRun({ auto_approve: false });
      setActiveRun(res.details);
      await refreshObs();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const handleReRun = async () => {
    if (!activeRun) return;
    try {
      setError(null);
      const res = await resumeRun(activeRun.run_id);
      setActiveRun(res.details);
      await refreshObs();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const handleTriggerSaga = async () => {
    try {
      setError(null);
      const res = await startRun({ auto_approve: true, inject_notify_dead_letter: true });
      setActiveRun(res.details);
      await refreshObs();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const handleApprove = async (runId: string, stepId: string) => {
    try {
      setError(null);
      const res = await approveStep(runId, stepId, true);
      setActiveRun(res.details);
      await refreshObs();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const handleRoleChange = async (userId: string, role: UserRole) => {
    try {
      setError(null);
      await updateUserRole(userId, role);
      await refreshObs();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6">
      <header className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <h1 className="text-2xl font-bold text-white">Topic 11 — Executable Workflow Automation</h1>
          <p className="text-sm text-slate-400">
            Resumable Parallel DAG Engine · RBAC Auth · Deterministic Idempotency · HITL Gate · Saga Compensation
          </p>
        </div>
        <div className="flex items-center gap-3">
          <div className="text-right">
            <div className="text-sm font-semibold text-white">{user.username}</div>
            <span
              className={`inline-block rounded-full border px-2 py-0.5 text-[10px] font-mono uppercase ${
                ROLE_BADGE_COLORS[user.role]
              }`}
            >
              {user.role}
            </span>
          </div>
          <button
            onClick={handleLogout}
            className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-300 hover:border-slate-500 hover:text-white"
          >
            Sign Out
          </button>
        </div>
      </header>

      {error && (
        <div className="rounded-xl border border-rose-500/60 bg-rose-950/40 p-4 text-sm text-rose-200">
          <strong className="font-semibold">Error:</strong> {error}
        </div>
      )}

      <ChaosControls
        activeRunId={activeRun?.run_id || null}
        canCreate={hasPerm("runs:create")}
        canResume={hasPerm("runs:resume")}
        canChaos={hasPerm("runs:chaos")}
        onStartNormal={handleStartNormal}
        onReRunIdempotency={handleReRun}
        onTriggerSaga={handleTriggerSaga}
      />

      <div className="grid gap-6 lg:grid-cols-2">
        <DagVisualizer defs={defs} run={activeRun} />
        <div className="space-y-6">
          <ApprovalPanel
            run={activeRun}
            canApprove={hasPerm("runs:approve")}
            onApprove={handleApprove}
          />
          <ObservabilityDashboard metrics={metrics} ledger={ledger} events={events} />
        </div>
      </div>

      {hasPerm("users:manage") && (
        <AdminPanel
          currentUser={user}
          users={users}
          auditLogs={auditLogs}
          onRoleChange={handleRoleChange}
        />
      )}
    </div>
  );
}
