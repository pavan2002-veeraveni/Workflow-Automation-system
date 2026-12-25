# Implementation Guide

## 1. Backend Modules (`backend/`)
- **`engine.py`**: Implements `Step`, `topological_levels()`, `run_workflow()`, `_execute_single_step()`, and `_run_compensations()`. Thread-safe SQLite access via `_DB_LOCK`.
- **`idempotent.py`**: Implements `idempotency_key(step, payload)` using SHA-256 over canonical sorted JSON (strictly no timestamps or random UUIDs). `once()` checks both `side_effects.json` and SQLite before executing `effect(payload)`.
- **`agent_runtime.py`**: Bounded `DocumentAgent` implementing a 4-step Reason -> Act -> Observe loop (`normalize_text`, `classify_category`, `extract_amount`, `extract_invoice_id`) using a deterministic local runtime (`deterministic_local_agent`) with zero API keys required.
- **`steps.py`**: Defines the 7-step `build_invoice_workflow(classify_retries=4)` DAG, including `compensate_ledger` for Saga rollbacks.
- **`observability.py`**: Appends structured JSON lines to `events.jsonl` and SQLite `events`, and computes per-step reliability (`success_rate_pct`, `mean_attempts`, `p95_duration_ms`, `dead_letter_count`). Supports `WORKFLOW_EVENTS_PATH` and `WORKFLOW_DB_PATH`.
- **`api.py`**: FastAPI server initializing all SQLite tables on startup and exposing `/api/health`, `/api/workflow/definition`, `/api/runs`, `/api/runs/{run_id}/resume`, `/api/runs/{run_id}/approve/{step_id}`, `/api/ledger`, `/api/observability/events`, and `/api/observability/metrics`.

## 2. Frontend Modules (`frontend/src/`)
- **`App.tsx`**: Coordinates state and polls observability endpoints after every workflow action.
- **`components/DagVisualizer.tsx`**: Renders the 6 topological levels (including the 2-column parallel branch) with color-coded statuses, attempt counts, durations, and idempotency keys.
- **`components/ApprovalPanel.tsx`**: Displays the Agent's extracted JSON payload when paused at `review` and provides the **Approve & Resume** action.
- **`components/ChaosControls.tsx`**: One-click triggers for Normal HITL Run, Idempotency Double-Run, and Dead-Letter Saga Rollback.
- **`components/ObservabilityDashboard.tsx`**: Displays the per-step reliability table, Idempotency & Saga ledger, and live structured event stream.

## 3. Running Locally
### Backend
```bash
cd backend
pip install -r requirements.txt
uvicorn api:app --reload --port 8011
```
### Frontend
```bash
cd frontend
npm ci
npm run dev
```
### Automated Proofs & Tests
```bash
python -m pytest backend/tests/test_workflow.py -v
python backend/scripts/run_proofs.py
```
