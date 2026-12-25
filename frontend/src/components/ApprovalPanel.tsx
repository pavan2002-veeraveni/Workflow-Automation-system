import React from "react";
import { RunDetails } from "../types";

export const ApprovalPanel: React.FC<{
  run: RunDetails | null;
  canApprove: boolean;
  onApprove: (runId: string, stepId: string) => void;
}> = ({ run, canApprove, onApprove }) => {
  if (!run || run.status !== "awaiting_approval") {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
        <h2 className="text-lg font-semibold text-white">Human-in-the-Loop Gate</h2>
        <p className="mt-2 text-sm text-slate-400">
          No active approval gate awaiting review for the selected run.
        </p>
      </div>
    );
  }

  const classifyOut = run.steps?.classify?.output || {};

  return (
    <div className="rounded-xl border border-amber-500/60 bg-amber-950/20 p-5">
      <h2 className="text-lg font-semibold text-amber-300">Approval Required: review</h2>
      <p className="mt-1 text-sm text-slate-300">
        Inspect the Agent extraction before authorizing irreversible ledger posting:
      </p>
      <pre className="mt-3 overflow-x-auto rounded bg-slate-950 p-3 text-xs text-emerald-300">
        {JSON.stringify(classifyOut, null, 2)}
      </pre>
      <div className="mt-4 flex items-center gap-3">
        <button
          onClick={() => onApprove(run.run_id, "review")}
          disabled={!canApprove}
          className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-500 disabled:cursor-not-allowed disabled:opacity-40"
        >
          Approve &amp; Resume Workflow
        </button>
        {!canApprove && (
          <span className="text-xs text-amber-300">
            Requires <code>approver</code> or <code>admin</code> role.
          </span>
        )}
      </div>
    </div>
  );
};
