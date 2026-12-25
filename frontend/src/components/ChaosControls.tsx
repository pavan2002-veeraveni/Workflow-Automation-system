import React from "react";

export const ChaosControls: React.FC<{
  activeRunId: string | null;
  onStartNormal: () => void;
  onReRunIdempotency: () => void;
  onTriggerSaga: () => void;
}> = ({ activeRunId, onStartNormal, onReRunIdempotency, onTriggerSaga }) => {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
      <h2 className="text-lg font-semibold text-white">Workflow &amp; Chaos Controls</h2>
      <div className="mt-3 flex flex-wrap gap-3">
        <button
          onClick={onStartNormal}
          className="rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-500"
        >
          Start Invoice Run (HITL Gate)
        </button>
        <button
          onClick={onReRunIdempotency}
          disabled={!activeRunId}
          className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-40"
        >
          Re-Run Same run_id (Prove Idempotency)
        </button>
        <button
          onClick={onTriggerSaga}
          className="rounded-lg bg-rose-600 px-4 py-2 text-sm font-medium text-white hover:bg-rose-500"
        >
          Trigger Dead-Letter (Prove Saga Rollback)
        </button>
      </div>
    </div>
  );
};
