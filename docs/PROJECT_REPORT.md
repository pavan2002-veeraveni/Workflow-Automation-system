# Project Report — Topic 11: Executable Workflow Automation System

**Author / Repository:** [`pavan2002-veeraveni/Workflow-Automation-system`](https://github.com/pavan2002-veeraveni/Workflow-Automation-system)  
**Live Production URL:** https://workflow-automation-system-seven.vercel.app  
**Stack:** Python 3.12 · FastAPI · SQLite · React 18 · TypeScript · Vite · Tailwind CSS · Docker Compose · Nginx · GitHub Actions · Vercel Services (Beta)

---

## 1. Executive Summary

This project delivers a production-ready, full-stack **Executable Workflow Automation System** for the **Topic 11** assessment. It automates a realistic **7-step invoice intake and payment processing pipeline** using a resumable, parallel **Directed Acyclic Graph (DAG)** engine backed by SQLite, deterministic SHA-256 idempotency, a single justified agentic step (`classify`), a Human-in-the-Loop (HITL) approval gate (`review`), reverse-order **Saga compensating transactions**, structured JSONL observability, and **Role-Based Access Control (RBAC)** with `scrypt` password hashing and signed HS256 JWTs.

Beyond the core assessment deliverables, the system is fully containerized with **Docker Compose + Nginx**, verified by a 5-job **GitHub Actions CI/CD pipeline**, and deployed live to **Vercel Services**.

---

## 2. Planning & Design

### 2.1 Problem Statement & Objectives
Most real-world automation systems fail when built as unconstrained AI agent loops ("agents all the way down"). The goal was to build a reliable workflow engine that follows four core engineering principles:
1. **Deterministic core, narrow AI boundary:** Use rules wherever exact assertions suffice; invoke an agent *only* for messy, unstructured input requiring judgement.
2. **Crash-safe resumability:** Persist every step transition to SQLite so killed/crashed runs skip completed steps on restart.
3. **Zero duplicate side effects:** Guard every writing step with deterministic idempotency keys derived strictly from canonical payloads—never timestamps.
4. **Defense in depth:** Require human sign-off before irreversible financial posting, support Saga rollback on downstream dead-letters, and enforce server-side RBAC on every API route.

### 2.2 Process Selection: 7-Step Invoice Intake DAG
```mermaid
flowchart LR
    A["ingest (Rule)"] --> B["validate_schema (Rule, parallel)"]
    A --> C["check_vendor (Rule, parallel)"]
    B --> D["classify (Agent: Reason-Act-Observe)"]
    C --> D
    D --> E["review (HITL Approval Gate)"]
    E --> F["post_to_ledger (Rule, Idempotent + Saga)"]
    F --> G["notify (Rule, Idempotent)"]
```

### 2.3 Rule vs. Agent Justification Matrix
| Step | Type | Justification |
| :--- | :--- | :--- |
| `ingest` | **Rule** | Fixed payload/file read; deterministic and latency-sensitive. |
| `validate_schema` | **Rule** | Exact length assertion; zero judgement required. |
| `check_vendor` | **Rule** | Exact set membership lookup against approved vendor registry. |
| `classify` | **Agent** | Unstructured free-text invoices vary in layout; bounded Reason → Act → Observe loop extracts spend category, total amount, and invoice number. |
| `review` | **HITL Gate** | High-stakes financial checkpoint requiring explicit human approval before irreversible posting. |
| `post_to_ledger` | **Rule** | Irreversible financial mutation; must be 100% deterministic, idempotent, and Saga-reversible. |
| `notify` | **Rule** | Fixed-template notification dispatch; must be deterministic and idempotent. |

**Why certain steps must never become agentic:** Steps performing exact compliance checks (`validate_schema`, `check_vendor`) or irreversible side effects (`post_to_ledger`, `notify`) must remain deterministic. Probabilistic execution risks hallucinated amounts, duplicate ledger charges, or bypassed vendor controls.

### 2.4 Security & RBAC Design
Four least-privilege roles protect every API endpoint (except `/api/health`, `/api/auth/login`, and `/api/auth/register`):

| Capability | `viewer` | `operator` | `approver` | `admin` |
| :--- | :---: | :---: | :---: | :---: |
| View DAG, runs, ledger, events, metrics | ✅ | ✅ | ✅ | ✅ |
| Start & resume workflow runs | ❌ | ✅ | ✅ | ✅ |
| Approve/reject HITL gate & `auto_approve` | ❌ | ❌ | ✅ | ✅ |
| Trigger Saga fault injection (`runs:chaos`) | ❌ | ❌ | ❌ | ✅ |
| Manage users/roles & view audit logs | ❌ | ❌ | ❌ | ✅ |

### 2.5 Deployment Architecture
```mermaid
flowchart TD
    U["Browser / Client"] --> V["Vercel Services Edge Router / Nginx Proxy"]
    V -->|"/api/*"| B["FastAPI Backend (Python 3.12)"]
    V -->|"/*"| F["React + TypeScript + Vite SPA"]
    B --> DB["SQLite: runs, step_state, side_effects, events, users, audit_logs"]
    B --> E["events.jsonl & side_effects.json"]
```

---

## 3. Implementation

### 3.1 Repository Structure
```text
topic11_workflow_automation/
├── .github/workflows/ci-cd.yml      # 5-job GitHub Actions CI/CD pipeline
├── docker-compose.yml               # Local full-stack Docker orchestration
├── vercel.json                      # Vercel Services (frontend + backend) config
├── events.jsonl                     # 467 structured events (30 pre-fix + 30 post-fix)
├── side_effects.json                # Deterministic idempotency & Saga ledger
├── backend/
│   ├── api.py                       # FastAPI REST API + RBAC route protection
│   ├── auth.py                      # scrypt hashing, HS256 JWTs, users & audit logs
│   ├── engine.py                    # Parallel resumable DAG engine + Saga runner
│   ├── idempotent.py                # SHA-256 canonical payload keys + once()
│   ├── agent_runtime.py             # Bounded 4-step Reason-Act-Observe agent
│   ├── steps.py                     # 7-step invoice workflow + Saga compensator
│   ├── observability.py             # JSONL + SQLite event emitter & metrics aggregator
│   ├── requirements.txt             # Exact pinned Python dependencies
│   ├── Dockerfile                   # python:3.12-slim non-root container
│   ├── scripts/run_proofs.py        # Automated proof & 30-run benchmark generator
│   └── tests/
│       ├── test_workflow.py         # 7 DAG/idempotency/HITL/Saga/metrics tests
│       └── test_auth_rbac.py        # 6 Auth/JWT/RBAC/serverless compatibility tests
├── frontend/
│   ├── src/App.tsx                  # Auth gate, dashboard layout, role-aware actions
│   ├── src/api.ts                   # Bearer token client + 401 handler
│   ├── src/types.ts                 # Shared TypeScript interfaces
│   ├── src/components/
│   │   ├── AuthPanel.tsx            # Sign In / Register (viewer) + demo quick-fill
│   │   ├── AdminPanel.tsx           # User role management & RBAC security audit log
│   │   ├── DagVisualizer.tsx        # 6-level DAG visualizer with parallel row
│   │   ├── ApprovalPanel.tsx        # HITL review & approve panel
│   │   ├── ChaosControls.tsx        # Start, idempotent re-run, and Saga controls
│   │   └── ObservabilityDashboard.tsx # Metrics table, ledger, and event stream
│   ├── Dockerfile                   # Multi-stage node:20-alpine -> nginx:1.27-alpine
│   └── nginx.conf                   # SPA fallback, /api/ proxy, /healthz
├── traces/                          # 4 structured JSON execution traces
└── docs/                            # 10 project documentation files
```

### 3.2 Key Technical Details
- **Parallel DAG Engine (`backend/engine.py`):** `topological_levels()` partitions steps into dependency waves and raises `ValueError` on cycles or missing dependencies. Parallel waves run concurrently via `ThreadPoolExecutor` with thread-safe SQLite locking (`_DB_LOCK`). Every step persists `status`, JSON `output`, `attempts`, `duration_ms`, and `idempotency_key` into `step_state`.
- **Deterministic Idempotency (`backend/idempotent.py`):** Computes a 20-char SHA-256 key from `step + ":" + json.dumps(payload, sort_keys=True, default=str)`. `once()` checks the ledger before executing side effects and supports `mark_compensated()` for Saga rollbacks.
- **Bounded Agent Runtime (`backend/agent_runtime.py`):** `DocumentAgent` executes a deterministic local 4-step Reason → Act → Observe loop (`normalize_text`, `classify_category`, `extract_amount`, `extract_invoice_id`) with zero external API keys required.
- **Saga Compensation (`backend/engine.py`, `backend/steps.py`):** On downstream `dead_letter` (e.g., `notify`), `_run_compensations()` walks completed steps in reverse topological order and invokes `compensate_ledger()`, marking `post_to_ledger` as `compensated: true` (`action: "void_ledger_entry"`, `status: "reversed"`).
- **Observability (`backend/observability.py`):** Emits structured JSON events (`run_id`, `step`, `status`, `attempt`, `duration_ms`, `idempotency_key`, `timestamp`, `metadata`) to both `events.jsonl` and SQLite `events`, computing per-step success rate, mean attempts, p95 duration, and dead-letter count.
- **Zero-Extra-Dep RBAC (`backend/auth.py`):** Uses Python stdlib `hashlib.scrypt` (random 16-byte salt per user), `hmac.compare_digest`, and RFC 7519 HS256 JWTs. Self-registration forces `viewer`; approvals ignore client-supplied `approved_by` and record the authenticated `username`; admins cannot demote themselves or the last active admin.
- **Serverless & Container Compatibility:** Supports `WORKFLOW_DB_PATH`, `WORKFLOW_EVENTS_PATH`, `WORKFLOW_LEDGER_PATH`, `AUTH_SECRET_KEY`, `AUTH_TOKEN_TTL_SECONDS`, and `AUTH_SEED_DEMO_USERS`, automatically defaulting to writable `/tmp` paths when `VERCEL` is set.

---

## 4. Execution Guide

### 4.1 Run via Docker Compose (Recommended Local Stack)
```bash
docker compose up -d --build --wait
# Frontend (Nginx + SPA + /api proxy): http://localhost:5174
# Backend API & Swagger UI:            http://localhost:8011/docs
```

### 4.2 Run Without Docker
```bash
# Backend
cd backend && pip install -r requirements.txt && uvicorn api:app --reload --port 8011

# Frontend (new terminal)
cd frontend && npm ci && npm run dev
```

### 4.3 Run Automated Tests & Proofs
```bash
python -m pytest backend/tests/ -v
python backend/scripts/run_proofs.py
```

### 4.4 Demo RBAC Accounts (Seeded for Local/Evaluation)
| Username | Password | Role |
| :--- | :--- | :--- |
| `admin` | `AdminPass123!` | `admin` |
| `approver` | `ApproverPass123!` | `approver` |
| `operator` | `OperatorPass123!` | `operator` |
| `viewer` | `ViewerPass123!` | `viewer` |

---

## 5. Testing & Quality Assurance

### 5.1 Automated Test Suite (13/13 Passing)
- **`backend/tests/test_workflow.py` (7 tests):**
  - `test_01_topological_levels_and_parallelism`
  - `test_02_cycle_detection`
  - `test_03_idempotency_key_is_deterministic`
  - `test_04_hitl_pause_and_resume`
  - `test_05_double_run_idempotency`
  - `test_06_saga_compensation_on_dead_letter`
  - `test_07_observability_metrics_computation`
- **`backend/tests/test_auth_rbac.py` (6 tests):**
  - `test_01_password_hashing_and_jwt_integrity`
  - `test_02_unauthenticated_requests_rejected_except_health`
  - `test_03_invalid_login_and_self_registration_defaults_to_viewer`
  - `test_04_rbac_matrix_across_all_roles`
  - `test_05_admin_role_promotion_and_self_demotion_guard`
  - `test_06_serverless_multi_instance_token_compatibility`

### 5.2 GitHub Actions CI/CD Pipeline (5/5 Jobs Green)
Defined in [`.github/workflows/ci-cd.yml`](../.github/workflows/ci-cd.yml):
1. **`backend-ci`** — `compileall`, `pytest backend/tests/ -v`, `run_proofs.py`, `TestClient` RBAC & workflow smoke test, uploads `backend-proofs` artifact.
2. **`frontend-ci`** — `npm ci`, `npx tsc --noEmit`, `npm run build`, uploads `frontend-dist` artifact.
3. **`fullstack-integration`** — boots live `uvicorn` + `vite preview`, verifies `401` unauthenticated, admin login, CORS headers, and live HITL round trip.
4. **`docker-ci`** — validates `docker compose config`, builds & starts stack, verifies `/healthz`, `/api/health`, `401` unauthenticated, admin login, and `pytest tests/ -v` inside the backend container.
5. **`package-and-deploy`** — assembles `topic11-fullstack-<sha>.tar.gz` release bundle (`backend/`, `frontend/dist/`, `docs/`, `proofs/`, `release-manifest.json`), publishes GitHub Releases on `v*` tags, and supports optional deploy webhooks.

---

## 6. Issues Identified & Resolved During Build & Deployment

| # | Issue Discovered | Root Cause | Resolution |
| :-: | :--- | :--- | :--- |
| 1 | Blank dark frontend screen on `localhost:5174` | Port/IPv6 collision: another local app (`Topic 10`) owned `[::1]:8000`; `404` JSON crashed `defs.map()` | Moved Topic 11 dev backend to `127.0.0.1:8011`, added `r.ok` checks, array guards, and inline error banner |
| 2 | Empty metrics & events when running from `backend/` | Relative `Path("events.jsonl")` missed root `events.jsonl` | Resolved defaults relative to `__file__` with env-var overrides |
| 3 | `tsc` build failed on `import.meta.env` | Missing Vite client type declarations | Added `frontend/src/vite-env.d.ts` |
| 4 | Invoice ID extracted as `"OICE"` (`LED-OICE`) | Regex `(?:INV\|INVOICE)` matched `INV` inside `INVOICE` | Changed to `\b(?:INVOICE\|INV)\b[\s#:-]*([A-Z0-9-]+)` → `INV-2026-4402` / `INV-2026-0891` |
| 5 | Fresh SQLite DB lacked `events` table | `init_db()` only created `runs` & `step_state` | Called `init_events_db()` inside `init_db()` and initialized all tables at API startup |
| 6 | Nginx `/healthz` returned `application/octet-stream` | `add_header Content-Type` didn't override `default_type` | Replaced with `default_type text/plain;` |
| 7 | `events.jsonl` missing post-fix benchmark runs | `run_proofs.py` deleted `events_postfix.jsonl` without appending | Updated `run_proofs.py` to append both pre-fix and post-fix runs (`467` events total) and emit `docs/TRANSCRIPTS.md` |
| 8 | `test_auth_rbac.py` wrote test rows into repo artifacts | `api.py` didn't pass `events_path` / `_ledger_path` dynamically | Passed `observability.DEFAULT_EVENTS_PATH` and `idempotent.DEFAULT_LEDGER_PATH` dynamically; restored clean artifacts |
| 9 | Instant logout on live Vercel deployment | Parallel post-login fetches hit fresh serverless instances whose `/tmp/runs.db` generated different random `usr-<hex>` IDs (`9/12` → `401`) | Assigned deterministic demo IDs (`usr-demo-*`) and added `resolve_user_for_token()` fallback from verified HS256 JWT claims on `VERCEL=1` (`20/20` concurrent → `200 OK`) |

---

## 7. Verified Results

### 7.1 Functional Proofs (`backend/scripts/run_proofs.py`)
| Proof | Run ID | Verified Outcome | Artifact |
| :--- | :--- | :--- | :--- |
| **Crash & Resume** | `proof-crash-resume-01` | Killed via `SIGKILL` after `ingest` & `check_vendor`; both skipped on resume; finished `completed` | `traces/trace_01_crash_resume.json` |
| **Double-Run Idempotency** | `proof-idempotency-02` | Ledger stayed at `4` entries across both runs (`duplicate_side_effects: 0`) | `traces/trace_04_double_run_idempotency.json` |
| **HITL Pause/Approve/Resume** | `proof-hitl-03` | Paused at `review`, resumed to `completed` (`INV-2026-4402`, `$4,850.00`) | `traces/trace_02_hitl_approval.json` |
| **Saga Compensation** | `proof-saga-04` | `notify` dead-lettered → `post_to_ledger` voided (`action: void_ledger_entry`, `status: reversed`) | `traces/trace_03_saga_compensation.json` |

Full readable summaries are recorded in [`docs/TRANSCRIPTS.md`](TRANSCRIPTS.md).

### 7.2 30-Run Reliability Benchmark (`events.jsonl`)
| Step | Pre-Fix Success % (`retries=1`, fail rate `0.40`) | Pre-Fix Dead-Letters | Pre-Fix Mean Attempts | Post-Fix Success % (`retries=4`, fail rate `0.15`) | Post-Fix Dead-Letters | Post-Fix Mean Attempts |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `ingest` | 100.0% | 0 | 1.00 | 100.0% | 0 | 1.00 |
| `validate_schema` | 100.0% | 0 | 1.00 | 100.0% | 0 | 1.00 |
| `check_vendor` | 100.0% | 0 | 1.00 | 100.0% | 0 | 1.00 |
| **`classify`** | **83.33%** | **5** | **1.37** | **100.0%** | **0** | **1.23** |
| `review` | 100.0% (25/25) | 0 | 1.00 | 100.0% (30/30) | 0 | 1.00 |
| `post_to_ledger` | 100.0% (25/25) | 0 | 1.00 | 100.0% (30/30) | 0 | 1.00 |
| `notify` | 100.0% (25/25) | 0 | 1.00 | 100.0% (30/30) | 0 | 1.00 |

### 7.3 Live Deployment & CI/CD Results
- **Local Automated Tests:** `13 passed in 7.08s` (`test_workflow.py` + `test_auth_rbac.py`)
- **Docker Compose Live Verification:** `12 passed in 3.86s` inside `backend` container *(prior to adding `test_06`; subsequent GitHub Actions `docker-ci` runs all 13 tests)*; `frontend` & `backend` both `healthy`; `unauth → 401`, `viewer create → 403`, `admin → 200`, volume persistence verified across restart
- **GitHub Actions CI/CD:** All 5 jobs passed on every push (`51740467563`, `51741577649`, `51742180498`, `51743290035`)
- **Live Vercel Production (`https://workflow-automation-system-seven.vercel.app`):**
  - Deployment `dpl_F2TrCE9gKiKQcRPYcmWpuaL6ddL6` (`READY`, `22s` build)
  - `GET /` → `200`, `GET /api/health` → `ok`
  - Unauthenticated `/api/workflow/definition` → `401`, `viewer` `POST /api/runs` → `403`
  - Concurrent burst test: **`12/12`** `admin` requests and **`8/8`** self-registered `viewer` requests returned **`200 OK`**
  - Zero runtime errors in Vercel error logs

---

## 8. Limitations & Recommended Next Steps
- **Persistent Serverless Database:** On Vercel Functions, `/tmp` SQLite resets on cold starts and is per-instance. Migrating `runs`, `step_state`, `side_effects`, `events`, `users`, and `audit_logs` to a managed Postgres database (e.g., Neon via Vercel Marketplace) will provide permanent multi-instance persistence.
- **Production Auth Hardening:** Set `AUTH_SEED_DEMO_USERS=false` before opening to real end users, and enable rate limiting/WAF rules on `/api/auth/login`.
- **LLM Integration (Optional):** `DocumentAgent` currently runs a deterministic offline Reason → Act → Observe loop; if live LLM extraction is needed later, wire an external provider behind strict schema validation while keeping all non-agentic steps deterministic.

---

## 9. Related Documentation
- [System Design & Architecture](SYSTEM_DESIGN.md)
- [Implementation Guide](IMPLEMENTATION_GUIDE.md)
- [API Reference](API_REFERENCE.md)
- [RBAC & Security Guide](RBAC_SECURITY.md)
- [Docker & Deployment Guide](DOCKER_AND_DEPLOYMENT.md)
- [CI/CD Pipeline Guide](CICD_PIPELINE.md)
- [Assessment Checklist & Rubric Mapping](ASSESSMENT_CHECKLIST.md)
- [Test Cases & Verification](TEST_CASES.md)
- [Execution Transcripts](TRANSCRIPTS.md)
- [30-Run Reliability Report](RELIABILITY_REPORT.md)
