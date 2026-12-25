import React from "react";
import { ReliabilityMetric, SideEffectRecord, WorkflowEvent } from "../types";

export const ObservabilityDashboard: React.FC<{
  metrics: ReliabilityMetric[];
  ledger: SideEffectRecord[];
  events: WorkflowEvent[];
}> = ({ metrics, ledger, events }) => {
  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
        <h2 className="mb-3 text-lg font-semibold text-white">Per-Step Reliability Metrics</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th className="py-2">Step</th>
                <th>Runs</th>
                <th>Success %</th>
                <th>Mean Attempts</th>
                <th>p95 (ms)</th>
                <th>Dead-Letters</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70 font-mono">
              {metrics.map((m) => (
                <tr key={m.step}>
                  <td className="py-2 font-semibold text-sky-300">{m.step}</td>
                  <td>{m.total_runs}</td>
                  <td className={m.success_rate_pct < 95 ? "text-rose-400" : "text-emerald-400"}>
                    {m.success_rate_pct}%
                  </td>
                  <td>{m.mean_attempts}</td>
                  <td>{m.p95_duration_ms}</td>
                  <td>{m.dead_letter_count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
        <h2 className="mb-3 text-lg font-semibold text-white">Idempotency &amp; Saga Ledger ({ledger.length})</h2>
        <div className="max-h-60 overflow-y-auto font-mono text-xs">
          {ledger.map((row) => (
            <div key={row.idempotency_key} className="flex items-center justify-between border-b border-slate-800 py-2">
              <span>
                {row.step} · <span className="text-sky-400">{row.idempotency_key}</span>
              </span>
              <span className={row.compensated ? "text-purple-400" : "text-emerald-400"}>
                {row.compensated ? "COMPENSATED (VOIDED)" : "COMMITTED"}
              </span>
            </div>
          ))}
        </div>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
        <h2 className="mb-3 text-lg font-semibold text-white">Recent Structured Events ({events.length})</h2>
        <div className="max-h-60 overflow-y-auto space-y-1 font-mono text-[11px] text-slate-300">
          {events.slice(-25).reverse().map((ev, i) => (
            <div key={i} className="truncate rounded bg-slate-950/70 px-2 py-1">
              [{ev.status}] {ev.run_id} / {ev.step} (attempt {ev.attempt}, {ev.duration_ms}ms)
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
