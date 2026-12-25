# API Reference — Topic 11 Workflow Automation

Base URLs:
- **Docker (via Nginx reverse proxy):** `http://localhost:5174/api`
- **Direct Backend (Docker):** `http://localhost:8011/api`
- **Local Dev (`uvicorn api:app --port 8011`):** `http://127.0.0.1:8011/api`
- **Interactive OpenAPI / Swagger UI:** `http://localhost:8011/docs`

All endpoints except `/api/health`, `/api/auth/login`, and `/api/auth/register` require **`Authorization: Bearer <access_token>`**. Missing/invalid tokens return **`401 Unauthorized`**; insufficient role permissions return **`403 Forbidden`** and are logged in `audit_logs`. See [`RBAC_SECURITY.md`](RBAC_SECURITY.md) for the full role matrix and demo accounts.

---

## Endpoints Summary

| Method | Path | Permission / Auth | Purpose |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | Public | Liveness/readiness health check |
| `POST` | `/api/auth/register` | Public | Self-register a `viewer` account and return JWT |
| `POST` | `/api/auth/login` | Public | Authenticate credentials and return HS256 JWT |
| `GET` | `/api/auth/me` | Authenticated | Return current user profile & effective permissions |
| `GET` | `/api/auth/users` | `users:manage` (`admin`) | List users (password hashes omitted) |
| `PATCH` | `/api/auth/users/{user_id}/role` | `users:manage` (`admin`) | Change a user's role |
| `GET` | `/api/auth/audit` | `audit:read` (`admin`) | View RBAC allow/deny security audit trail |
| `GET` | `/api/workflow/definition` | `workflow:read` | Return the 7-step DAG definition |
| `POST` | `/api/runs` | `runs:create` (+ `runs:auto_approve` / `runs:chaos` if flagged) | Start a new workflow run |
| `GET` | `/api/runs` | `runs:read` | List recent workflow runs |
| `GET` | `/api/runs/{run_id}` | `runs:read` | Retrieve full run state, step outputs, and event timeline |
| `POST` | `/api/runs/{run_id}/resume` | `runs:resume` | Resume a paused/crashed run (or prove idempotent re-run) |
| `POST` | `/api/runs/{run_id}/approve/{step_id}` | `runs:approve` | Approve or reject a HITL gate (actor attributed server-side) |
| `GET` | `/api/ledger` | `ledger:read` | List all recorded idempotent side effects and Saga compensations |
| `GET` | `/api/observability/events` | `observability:read` | Return recent structured JSON events (`?limit=200`) |
| `GET` | `/api/observability/metrics` | `observability:read` | Compute per-step reliability metrics across all events |

---

## Endpoint Details

### `GET /api/health`
Returns server status.
```json
{ "status": "ok" }
```

### `GET /api/workflow/definition`
Returns the ordered list of DAG step definitions (`ingest`, `validate_schema`, `check_vendor`, `classify`, `review`, `post_to_ledger`, `notify`), including `depends_on`, `retries` (`classify` defaults to `4`), `requires_approval`, `step_type`, `has_compensation`, and `description`.

### `POST /api/runs`
Starts a new workflow execution.

**Request body (`StartRunRequest`):**
| Field | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `run_id` | `string \| null` | auto (`run-<hex8>`) | Deterministic identifier used for resume/idempotency |
| `document_text` | `string` | sample Acme Cloud invoice (`$4,250.00`) | Raw unstructured invoice text |
| `auto_approve` | `boolean` | `false` | If `true`, pre-approves `review` gate |
| `inject_notify_dead_letter` | `boolean` | `false` | Simulates `notify` dead-letter to trigger Saga rollback |

**Response (`200`):**
```json
{
  "run_id": "run-a1b2c3d4",
  "status": "awaiting_approval",
  "details": { "...": "full RunDetails object" }
}
```

### `GET /api/runs`
Returns up to 50 recent runs ordered by `updated_at DESC`.

### `GET /api/runs/{run_id}`
Returns full `RunDetails` (`run_id`, `workflow_name`, `status`, `input_payload`, `steps`, `events`). Returns **`404`** with `{"detail": "Run not found"}` if the ID does not exist.

### `POST /api/runs/{run_id}/resume`
Re-invokes `run_workflow()` for the given `run_id`. Already-completed steps are skipped and hydrated from SQLite; side-effecting steps (`post_to_ledger`, `notify`) are skipped by deterministic idempotency keys. Returns **`404`** if `run_id` does not exist.

### `POST /api/runs/{run_id}/approve/{step_id}`
**Request body (`ApproveRequest`):**
```json
{
  "approved": true,
  "approved_by": "finance_manager"
}
```
- If `approved: false`: returns `{"run_id": "...", "status": "rejected", "step_id": "review"}`.
- If `approved: true`: sets `approved:{step_id} = True`, resumes the workflow, and returns `{ "run_id", "status", "details" }`.
- Returns **`404`** if `run_id` does not exist.

### `GET /api/ledger`
Returns all rows from the SQLite `side_effects` table ordered by `created_at DESC`, including `idempotency_key`, `run_id`, `step`, `result`, `compensated`, `compensation_result`, and `created_at`.

### `GET /api/observability/events?limit=200`
Returns the most recent `limit` structured events from `events.jsonl`.

### `GET /api/observability/metrics`
Computes per-step reliability metrics (`total_runs`, `success_count`, `dead_letter_count`, `success_rate_pct`, `mean_attempts`, `p95_duration_ms`) from up to 5,000 events in `events.jsonl`.

---

## Quick `curl` Examples

```bash
# Health check
curl http://localhost:5174/api/health

# Start a run (pauses at HITL review gate)
curl -X POST http://localhost:5174/api/runs \
  -H "Content-Type: application/json" \
  -d '{"run_id":"demo-01","auto_approve":false}'

# Approve and resume
curl -X POST http://localhost:5174/api/runs/demo-01/approve/review \
  -H "Content-Type: application/json" \
  -d '{"approved":true,"approved_by":"cfo"}'

# Prove idempotency (re-run same run_id)
curl -X POST http://localhost:5174/api/runs/demo-01/resume

# Trigger Saga rollback
curl -X POST http://localhost:5174/api/runs \
  -H "Content-Type: application/json" \
  -d '{"run_id":"demo-saga-01","auto_approve":true,"inject_notify_dead_letter":true}'
```
