import React from "react";

export const ChaosControls: React.FC<{
  activeRunId: string | null;
  canCreate: boolean;
  canResume: boolean;
  canChaos: boolean;
  onStartNormal: () => void;
  onReRunIdempotency: () => void;
  onTriggerSaga: () => void;
}> = ({
  activeRunId,
  canCreate,
  canResume,
  canChaos,
  onStartNormal,
  onReRunIdempotency,
  onTriggerSaga,
}) => {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold text-white">Workflow &amp; Chaos Controls</h2>
        {!canCreate && (
          <span className="rounded bg-slate-800 px-2 py-0.5 text-xs text-amber-300">
            Read-only access (requires operator/approver/admin to execute)
          </span>
        )}
      </div>
      <div className="mt-3 flex flex-wrap gap-3">
        <button
          onClick={onStartNormal}
          disabled={!canCreate}
          title={canCreate ? "Start a new invoice run" : "Requires runs:create permission"}
          className="rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-500 disabled:cursor-not-allowed disabled:opacity-40"
        >
          Start Invoice Run (HITL Gate)
        </button>
        <button
          onClick={onReRunIdempotency}
          disabled={!activeRunId || !canResume}
          title={canResume ? "Re-run with same run_id" : "Requires runs:resume permission"}
          className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-40"
        >
          Re-Run Same run_id (Prove Idempotency)
        </button>
        <button
          onClick={onTriggerSaga}
          disabled={!canChaos}
          title={canChaos ? "Admin-only Saga rollback test" : "Requires admin runs:chaos permission"}
          className="rounded-lg bg-rose-600 px-4 py-2 text-sm font-medium text-white hover:bg-rose-500 disabled:cursor-not-allowed disabled:opacity-40"
        >
          Trigger Dead-Letter (Prove Saga Rollback)
        </button>
      </div>
    </div>
  );
};
