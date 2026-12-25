# Topic 11 — Executable Workflow Automation

A production-grade, resumable **DAG Workflow Automation System** with a separated **Python/FastAPI Backend**, **React/TypeScript Frontend**, and **SQLite Database**, complete with deterministic idempotency, Human-in-the-Loop (HITL) approval gates, structured JSONL observability, and Saga compensating transactions.

## Quick Start
```bash
# 1. Run Backend Tests & Automated Proofs (generates events.jsonl, traces/, side_effects.json)
python backend/tests/test_workflow.py
python backend/scripts/run_proofs.py

# 2. Start Backend API
cd backend && pip install -r requirements.txt && uvicorn api:app --reload --port 8000

# 3. Start Frontend Dashboard
cd frontend && npm install && npm run dev
```

## Rule vs. Agent Justification Table
| Step | Type | Justification |
| :--- | :--- | :--- |
| `ingest` | Rule | Fixed file/payload read; deterministic and latency-sensitive. |
| `validate_schema` | Rule | Exact length/schema assertion; zero judgement required. |
| `check_vendor` | Rule | Exact set membership lookup against approved vendor registry. |
| `classify` | **Agent** | Inbound invoices arrive as messy, unstructured free text with varying layouts; requires judgement to classify spend category and extract total amount. |
| `review` | HITL Gate | High-stakes financial checkpoint requiring explicit human sign-off before irreversible posting. |
| `post_to_ledger` | Rule | Irreversible financial write; must be 100% deterministic and idempotent. |
| `notify` | Rule | Fixed-template webhook/email dispatch; must be deterministic and idempotent. |

## Which Steps Should Never Become Agentic?
Steps that perform **irreversible side effects, exact schema/policy validation, or financial ledger mutations** (`validate_schema`, `check_vendor`, `post_to_ledger`, and `notify`) must never become agentic. Agents are probabilistic by nature: introducing non-determinism into a financial ledger write or compliance gate risks hallucinated amounts, duplicate charges, or bypassed vendor controls. Deterministic code provides exact assertions, sub-millisecond latency, and mathematically provable idempotency—reserving agents strictly for messy, unstructured inputs where a rule cannot reliably generalize.

## Reflection (300 Words)
Building this executable workflow engine reinforced a core principle of production AI engineering: **most of a reliable system should be boring, deterministic infrastructure, with agents confined to narrow, well-guarded boundaries.** In our 7-step invoice intake pipeline, six steps are deterministic rules or state gates, and only `classify` invokes an agent. That boundary immediately paid off during observability testing: when we injected transient failures across 30 runs, the structured `events.jsonl` log pinpointed `classify` as the sole reliability bottleneck (83.33% success, 5 dead-letters), while all deterministic steps held at 100%. Increasing the retry budget with exponential backoff brought `classify` to 100% without touching the rest of the graph.

Implementing true crash-and-resume via SQLite highlighted why step-level persistence and idempotency must be designed together. Killing a live subprocess mid-flight proved that persisting `step_state` after every step allows the engine to skip already-completed work (`ingest`, `check_vendor`) on restart. However, skipping completed steps is only safe if side-effecting steps (`post_to_ledger`, `notify`) are guarded by deterministic idempotency keys derived strictly from canonical payloads—never timestamps. Running the same `run_id` twice confirmed zero duplicate ledger entries.

Finally, adding the Human-in-the-Loop gate and Saga compensating transactions bridged the gap between a toy DAG and a production financial workflow. Pausing before `post_to_ledger` ensures a human verifies the agent's extracted total before money moves, while the Saga rollback (`void_ledger_entry`) guarantees that if downstream notification dead-letters, the ledger cleanly returns to its prior state.

## Documentation
- [System Design & Architecture](docs/SYSTEM_DESIGN.md)
- [Implementation Guide](docs/IMPLEMENTATION_GUIDE.md)
- [Test Cases & Verification](docs/TEST_CASES.md)
- [30-Run Reliability Report](docs/RELIABILITY_REPORT.md)
