import React from "react";
import { RunDetails, StepDef } from "../types";

const STATUS_COLORS: Record<string, string> = {
  done: "border-emerald-500 bg-emerald-950/40 text-emerald-200",
  awaiting_approval: "border-amber-400 bg-amber-950/40 text-amber-200",
  dead_letter: "border-rose-500 bg-rose-950/40 text-rose-200",
  compensated: "border-purple-400 bg-purple-950/40 text-purple-200",
  pending: "border-slate-700 bg-slate-900 text-slate-300",
};

export const DagVisualizer: React.FC<{ defs: StepDef[]; run: RunDetails | null }> = ({ defs, run }) => {
  const levels = [
    ["ingest"],
    ["validate_schema", "check_vendor"],
    ["classify"],
    ["review"],
    ["post_to_ledger"],
    ["notify"],
  ];

  const defMap = Object.fromEntries(defs.map((d) => [d.id, d]));

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
      <div className="mb-4 flex items-center justify-between">
        <h2 className="text-lg font-semibold text-white">DAG Execution Graph</h2>
        {run && (
          <span className="rounded-full bg-slate-800 px-3 py-1 text-xs font-mono text-sky-300">
            {run.run_id} · {run.status}
          </span>
        )}
      </div>
      <div className="space-y-3">
        {levels.map((lvl, idx) => (
          <div key={idx} className={`grid gap-3 ${lvl.length > 1 ? "grid-cols-2" : "grid-cols-1"}`}>
            {lvl.map((id) => {
              const def = defMap[id];
              const st = run?.steps?.[id];
              const status = st?.status || "pending";
              return (
                <div key={id} className={`rounded-lg border p-3 ${STATUS_COLORS[status] || STATUS_COLORS.pending}`}>
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-sm font-bold">{id}</span>
                    <span className="rounded bg-black/30 px-2 py-0.5 text-[11px] uppercase">
                      {def?.step_type || "rule"} · {status}
                    </span>
                  </div>
                  <p className="mt-1 text-xs opacity-80">{def?.description}</p>
                  {st && (
                    <div className="mt-2 flex gap-4 font-mono text-[11px] opacity-75">
                      <span>attempts: {st.attempts}</span>
                      <span>duration: {st.duration_ms}ms</span>
                      {st.idempotency_key && <span>key: {st.idempotency_key}</span>}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        ))}
      </div>
    </div>
  );
};
