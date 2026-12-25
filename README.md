# Topic 11 — Executable Workflow Automation

A production-grade, resumable **DAG Workflow Automation System** with a separated **Python/FastAPI Backend**, **React/TypeScript Frontend**, **SQLite Database**, **Docker Compose**, and **GitHub Actions CI/CD**, complete with deterministic idempotency, Human-in-the-Loop (HITL) approval gates, structured JSONL observability, and Saga compensating transactions.

## Quick Start
```bash
# 1. Run Backend Unit/Integration Tests
python -m pytest backend/tests/test_workflow.py -v

# 2. Run Automated Proofs (regenerates events.jsonl, side_effects.json, traces/, docs/TRANSCRIPTS.md)
python backend/scripts/run_proofs.py

# 3. Start Full Stack via Docker Compose
docker compose up -d --build --wait
# Frontend (Nginx + SPA + /api proxy): http://localhost:5174
# Backend API & Docs:                  http://localhost:8011/docs

# Or run locally without Docker:
cd backend && pip install -r requirements.txt && uvicorn api:app --reload --port 8011
cd frontend && npm ci && npm run dev
```

## How to Run Each Assessment Task
| Task | Verification Command | Artifact Produced |
| :--- | :--- | :--- |
| **Task 1 — DAG Engine & Crash-Resume** | `python backend/scripts/run_proofs.py` (`proof_1_crash_resume`) & `test_01`/`test_02` | `traces/trace_01_crash_resume.json`, `docs/TRANSCRIPTS.md` |
| **Task 2 — Idempotency & Side Effects** | `python backend/scripts/run_proofs.py` (`proof_2_idempotency`) & `test_03`/`test_05` | `side_effects.json`, `traces/trace_04_double_run_idempotency.json`, `docs/TRANSCRIPTS.md` |
| **Task 3 — Agentic Step & HITL Gate** | `python backend/scripts/run_proofs.py` (`proof_3_hitl`) & `test_04` | `traces/trace_02_hitl_approval.json`, `docs/TRANSCRIPTS.md` |
| **Task 4 — Observability & 30-Run Report** | `python backend/scripts/run_proofs.py` (`proof_5_benchmark`) & `test_07` | `events.jsonl` (pre-fix + post-fix), `docs/RELIABILITY_REPORT.md` |
| **Stretch Task — Saga Compensation** | `python backend/scripts/run_proofs.py` (`proof_4_saga`) & `test_06` | `traces/trace_03_saga_compensation.json`, `docs/TRANSCRIPTS.md` |

## Rule vs. Agent Justification Table
| Step | Type | Justification |
| :--- | :--- | :--- |
| `ingest` | Rule | Fixed file/payload read; deterministic and latency-sensitive. |
| `validate_schema` | Rule | Exact length/schema assertion; zero judgement required. |
| `check_vendor` | Rule | Exact set membership lookup against approved vendor registry. |
| `classify` | **Agent** | Inbound invoices arrive as messy, unstructured free text with varying layouts; requires judgement to classify spend category and extract total amount and invoice ID. |
| `review` | HITL Gate | High-stakes financial checkpoint requiring explicit human sign-off before irreversible posting. |
| `post_to_ledger` | Rule | Irreversible financial write; must be 100% deterministic and idempotent. |
| `notify` | Rule | Fixed-template webhook/email dispatch; must be deterministic and idempotent. |

## Which Steps Should Never Become Agentic?
Steps that perform **irreversible side effects, exact schema/policy validation, or financial ledger mutations** (`validate_schema`, `check_vendor`, `post_to_ledger`, and `notify`) must never become agentic. Agents are probabilistic by nature: introducing non-determinism into a financial ledger write or compliance gate risks hallucinated amounts, duplicate charges, or bypassed vendor controls. Deterministic code provides exact assertions, sub-millisecond latency, and mathematically provable idempotency—reserving agents strictly for messy, unstructured inputs where a rule cannot reliably generalize.

## Reflection (300 Words)
Building this executable workflow engine reinforced a core principle of production AI engineering: most of a reliable system should be boring, deterministic infrastructure, with agents confined to narrow, well-guarded boundaries. In our seven-step invoice intake pipeline, six steps are deterministic rules or state gates, and only `classify` invokes a bounded Reason-Act-Observe agent loop. That boundary immediately paid off during observability testing: when we injected transient failures across thirty benchmark runs, the structured `events.jsonl` log pinpointed `classify` as the sole reliability bottleneck (83.33% success, five dead-letters), while every deterministic step held at 100.0%. Raising the retry budget with exponential backoff from one retry to four and modeling improved timeout handling lifted `classify` to 100.0% across thirty follow-up runs without touching the rest of the graph.

Implementing true crash-and-resume via SQLite also clarified why step-level persistence and idempotency must be designed together. Killing a live subprocess mid-flight proved that persisting `step_state` immediately after every step allows the engine to skip already-completed work (`ingest` and `check_vendor`) on restart and hydrate downstream context from disk. However, skipping completed steps is only safe when side-effecting writes (`post_to_ledger` and `notify`) are guarded by deterministic idempotency keys derived strictly from canonical sorted payloads—never timestamps or random UUIDs. Running the same `run_id` twice confirmed zero duplicate ledger entries.

Finally, pairing the Human-in-the-Loop approval gate with Saga compensating transactions closed the gap between a simple DAG script and a resilient financial workflow. Pausing before `post_to_ledger` ensures a human inspects extracted invoice totals before money moves, while the reverse-order Saga rollback (`void_ledger_entry`) guarantees that if downstream notification dead-letters, the ledger returns cleanly to its prior state. Containerizing the stack and automating end-to-end proofs in GitHub Actions verified that every guarantee holds outside a developer laptop.

## Documentation
- [Complete Project Report (Planning, Implementation, Testing & Results)](docs/PROJECT_REPORT.md)
- [System Design & Architecture](docs/SYSTEM_DESIGN.md)
- [Implementation Guide](docs/IMPLEMENTATION_GUIDE.md)
- [API Reference](docs/API_REFERENCE.md)
- [RBAC & Security Guide](docs/RBAC_SECURITY.md)
- [Docker & Deployment Guide](docs/DOCKER_AND_DEPLOYMENT.md)
- [CI/CD Pipeline Guide](docs/CICD_PIPELINE.md)
- [Assessment Checklist & Rubric Mapping](docs/ASSESSMENT_CHECKLIST.md)
- [Test Cases & Verification](docs/TEST_CASES.md)
- [Execution Transcripts (Tasks 1–3 & Stretch)](docs/TRANSCRIPTS.md)
- [30-Run Reliability Report](docs/RELIABILITY_REPORT.md)
