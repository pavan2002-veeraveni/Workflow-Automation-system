# Topic 11 Assessment Checklist & Rubric Mapping

This document maps every requirement, deliverable, and rubric criterion from **Topic 11 — Executable Workflow Automation** directly to its implementation and verification evidence.

## Grading Criteria Alignment

| Criterion | Marks | Implementation | Verification Evidence |
| :--- | :---: | :--- | :--- |
| **DAG Engine** | 20 | [`backend/engine.py`](../backend/engine.py) — typed `Step`, `topological_levels()`, cycle/missing-dep errors, `ThreadPoolExecutor` parallel wave (`validate_schema` + `check_vendor`), SQLite resume | `test_01`, `test_02`, `traces/trace_01_crash_resume.json`, [`docs/TRANSCRIPTS.md`](TRANSCRIPTS.md) |
| **Idempotency** | 20 | [`backend/idempotent.py`](../backend/idempotent.py) — deterministic 20-char SHA-256 over canonical sorted payload (no timestamps), wired into `post_to_ledger` and `notify` | `test_03`, `test_05`, [`side_effects.json`](../side_effects.json), `traces/trace_04_double_run_idempotency.json`, [`docs/TRANSCRIPTS.md`](TRANSCRIPTS.md) |
| **Failure Handling** | 20 | Exponential backoff retries, `dead_letter` status with traceback, real subprocess `SIGKILL` crash-and-resume | `test_06`, `proof_1_crash_resume`, `traces/trace_01_crash_resume.json` |
| **Human-in-the-Loop** | 15 | `review` step (`requires_approval=True`) pauses workflow before irreversible `post_to_ledger`, persists `awaiting_approval` to SQLite, resumes on approval via engine & UI (`ApprovalPanel.tsx`) | `test_04`, `traces/trace_02_hitl_approval.json`, [`docs/TRANSCRIPTS.md`](TRANSCRIPTS.md) |
| **Observability** | 15 | [`backend/observability.py`](../backend/observability.py) — structured JSONL + SQLite `events` (`run_id`, `step`, `status`, `attempt`, `duration_ms`, `idempotency_key`, `timestamp`, `metadata`) and `compute_reliability_metrics()` | `test_07`, [`events.jsonl`](../events.jsonl) (`467` events, 30 pre-fix + 30 post-fix runs), [`docs/RELIABILITY_REPORT.md`](RELIABILITY_REPORT.md) |
| **Agentic Justification** | 10 | Single agent step (`classify` via bounded Reason→Act→Observe loop in [`backend/agent_runtime.py`](../backend/agent_runtime.py)); 6 deterministic/gate steps | Justification table below & in [`README.md`](../README.md) |
| **Saga Stretch Task** | +5 | `_run_compensations()` in [`backend/engine.py`](../backend/engine.py) + `compensate_ledger()` in [`backend/steps.py`](../backend/steps.py) | `test_06`, `traces/trace_03_saga_compensation.json`, [`docs/TRANSCRIPTS.md`](TRANSCRIPTS.md) |

## Rule vs. Agent Justification Table

| Step | Type | Why Rule or Agent? |
| :--- | :--- | :--- |
| `ingest` | **Rule** | Fixed payload/file read; deterministic and latency-sensitive. |
| `validate_schema` | **Rule** | Exact length assertion; zero judgement required. |
| `check_vendor` | **Rule** | Exact set membership check against approved vendor registry. |
| `classify` | **Agent** | Unstructured free-text invoices vary in layout; bounded Reason→Act→Observe loop classifies category and extracts total amount & invoice ID. *(Uses deterministic local runtime by default with zero external API keys.)* |
| `review` | **HITL Gate** | High-stakes financial checkpoint requiring human sign-off before irreversible posting. |
| `post_to_ledger` | **Rule** | Irreversible financial write; must be deterministic, idempotent, and Saga-reversible. |
| `notify` | **Rule** | Fixed-template notification dispatch; must be deterministic and idempotent. |

## Which Steps Should Never Become Agentic?
Steps performing **irreversible side effects, exact schema/policy validation, or financial ledger mutations** (`validate_schema`, `check_vendor`, `post_to_ledger`, and `notify`) must never become agentic. Probabilistic execution at these boundaries risks hallucinated amounts, duplicate charges, or bypassed vendor controls, whereas deterministic code guarantees exact assertions, sub-millisecond latency, and provable idempotency.

## Submission Checklist
- [x] `backend/engine.py`, `backend/idempotent.py`, `backend/steps.py`, `events.jsonl`, `docs/RELIABILITY_REPORT.md`
- [x] Crash-resume, double-run idempotency, HITL, and Saga transcripts (`docs/TRANSCRIPTS.md`)
- [x] Exact dependency version pins (`backend/requirements.txt` and `frontend/package.json`)
- [x] `traces/` folder with 4 structured JSON traces (`trace_01`..`trace_04`)
- [x] `README.md` with setup commands, per-task run table, and reflection (~285 words)
- [x] Zero API keys, tokens, or personal data in repository
- [x] Full-stack Docker Compose setup (`backend/Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml`)
- [x] GitHub Actions CI/CD workflow (`.github/workflows/ci-cd.yml`) passing 5/5 jobs
