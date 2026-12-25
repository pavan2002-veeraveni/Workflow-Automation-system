# System Design & Architecture — Executable Workflow Automation (Topic 11)

## 1. Architectural Overview
The system is designed with a strict separation of concerns across three tiers:
1. **Frontend (React + TypeScript + Vite + Tailwind CSS):** Interactive DAG visualizer, Human-in-the-Loop (HITL) approval console, Chaos/Proof controls, and Observability dashboard.
2. **Backend (Python + FastAPI):** Stateless HTTP API layer over a stateful, resumable DAG execution engine (`engine.py`), deterministic idempotency ledger (`idempotent.py`), bounded agent runtime (`agent_runtime.py`), and structured observability pipeline (`observability.py`).
3. **Database & Artifacts (SQLite + JSONL):** `runs.db` stores normalized relational state (`runs`, `step_state`, `side_effects`, `events`) while `events.jsonl`, `side_effects.json`, and `traces/*.json` provide portable audit artifacts.

## 2. DAG Topology (7-Step Invoice Intake)
```text
                 ┌──► [validate_schema] (Rule) ──┐
[ingest] (Rule) ─┤                               ├──► [classify] (AGENT) ──► [review] (HITL Gate) ──► [post_to_ledger] (Rule/Idempotent) ──► [notify] (Rule/Idempotent)
                 └──► [check_vendor]    (Rule) ──┘
```
- **Topological Levels:** `topological_levels()` partitions steps into waves. Level 1 (`validate_schema` and `check_vendor`) executes concurrently via `ThreadPoolExecutor`.
- **Cycle Protection:** Cycles or missing dependencies raise `ValueError` before any step executes.

## 3. Database Schema (`backend/runs.db`)
- **`runs`**: Tracks workflow-level status (`running`, `awaiting_approval`, `completed`, `dead_letter`, `compensated`).
- **`step_state`**: Composite primary key `(run_id, step)`. Persists status, JSON output, attempt count, duration, and idempotency key immediately after every step completes.
- **`side_effects`**: Primary key `idempotency_key`. Guarantees at-most-once execution and records Saga compensations (`compensated`, `compensation_result`).
- **`events`**: Append-only structured event log mirroring `events.jsonl`.

## 4. Reliability & Failure Patterns
- **Exponential Backoff Retries:** Transient exceptions retry up to `step.retries` times with `backoff_base * 2^(attempt-1)`.
- **Dead-Lettering:** Exhausted steps transition to `dead_letter` with truncated stack traces.
- **Crash-and-Resume:** Re-running a `run_id` loads `step_state`; steps marked `done` are skipped and their persisted outputs are hydrated into `ctx`.
- **Saga Compensation:** If a downstream step dead-letters (e.g., `notify`), the engine walks completed steps in reverse topological order and invokes `step.compensate(ctx, output)`, voiding the ledger entry and marking the run `compensated`.
