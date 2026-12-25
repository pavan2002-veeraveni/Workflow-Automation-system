import React, { useEffect, useState } from "react";
import {
  approveStep,
  fetchEvents,
  fetchLedger,
  fetchMetrics,
  fetchRunDetails,
  fetchWorkflowDef,
  resumeRun,
  startRun,
} from "./api";
import { ApprovalPanel } from "./components/ApprovalPanel";
import { ChaosControls } from "./components/ChaosControls";
import { DagVisualizer } from "./components/DagVisualizer";
import { ObservabilityDashboard } from "./components/ObservabilityDashboard";
import { ReliabilityMetric, RunDetails, SideEffectRecord, StepDef, WorkflowEvent } from "./types";

export default function App() {
  const [defs, setDefs] = useState<StepDef[]>([]);
  const [activeRun, setActiveRun] = useState<RunDetails | null>(null);
  const [metrics, setMetrics] = useState<ReliabilityMetric[]>([]);
  const [ledger, setLedger] = useState<SideEffectRecord[]>([]);
  const [events, setEvents] = useState<WorkflowEvent[]>([]);
  const [error, setError] = useState<string | null>(null);

  const refreshObs = async () => {
    const [m, l, e] = await Promise.all([fetchMetrics(), fetchLedger(), fetchEvents()]);
    setMetrics(Array.isArray(m) ? m : []);
    setLedger(Array.isArray(l) ? l : []);
    setEvents(Array.isArray(e) ? e : []);
  };

  useEffect(() => {
    Promise.all([fetchWorkflowDef().then((d) => setDefs(Array.isArray(d) ? d : [])), refreshObs()])
      .then(() => setError(null))
      .catch((err) => setError(err instanceof Error ? err.message : String(err)));
  }, []);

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

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6">
      <header className="border-b border-slate-800 pb-4">
        <h1 className="text-2xl font-bold text-white">Topic 11 — Executable Workflow Automation</h1>
        <p className="text-sm text-slate-400">
          Resumable Parallel DAG Engine · Deterministic Idempotency · HITL Gate · Saga Compensation · Observability
        </p>
      </header>

      {error && (
        <div className="rounded-xl border border-rose-500/60 bg-rose-950/40 p-4 text-sm text-rose-200">
          <strong className="font-semibold">API Error:</strong> {error}
        </div>
      )}

      <ChaosControls
        activeRunId={activeRun?.run_id || null}
        onStartNormal={handleStartNormal}
        onReRunIdempotency={handleReRun}
        onTriggerSaga={handleTriggerSaga}
      />

      <div className="grid gap-6 lg:grid-cols-2">
        <DagVisualizer defs={defs} run={activeRun} />
        <div className="space-y-6">
          <ApprovalPanel run={activeRun} onApprove={handleApprove} />
          <ObservabilityDashboard metrics={metrics} ledger={ledger} events={events} />
        </div>
      </div>
    </div>
  );
}
