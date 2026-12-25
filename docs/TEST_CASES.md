# Test Cases & Verification Report

All 7 unit and integration tests in `backend/tests/test_workflow.py` were executed and passed (`Ran 7 tests in 0.189s — OK`).

| Test ID | Test Name | Requirement Verified | Status |
| :--- | :--- | :--- | :--- |
| `TC-01` | `test_01_topological_levels_and_parallelism` | Verifies 6 topological levels with `validate_schema` and `check_vendor` grouped in parallel Level 1. | **PASS** |
| `TC-02` | `test_02_cycle_detection` | Verifies cyclic DAGs raise `ValueError` before execution. | **PASS** |
| `TC-03` | `test_03_idempotency_key_is_deterministic` | Verifies key order independence and 20-char SHA-256 determinism. | **PASS** |
| `TC-04` | `test_04_hitl_pause_and_resume` | Verifies workflow pauses at `review` (`awaiting_approval`) and completes after approval. | **PASS** |
| `TC-05` | `test_05_double_run_idempotency` | Verifies running the same `run_id` twice produces 0 duplicate ledger entries and `once()` returns `skipped: True`. | **PASS** |
| `TC-06` | `test_06_saga_compensation_on_dead_letter` | Verifies `notify` dead-letter triggers `compensate_ledger`, voiding the ledger entry and setting run status to `compensated`. | **PASS** |
| `TC-07` | `test_07_observability_metrics_computation` | Verifies structured JSONL events aggregate into per-step reliability metrics. | **PASS** |

## Live Proof Suite Verification (`backend/scripts/run_proofs.py`)
1. **Crash & Resume (`proof-crash-resume-01`):** Subprocess killed via `SIGKILL` mid-run after `ingest` and `check_vendor` completed. On resume, both steps were skipped (`skipped_on_resume: ["ingest", "check_vendor"]`) and the run reached `completed`. Saved to `traces/trace_01_crash_resume.json`.
2. **Double-Run Idempotency (`proof-idempotency-02`):** Ledger count remained `4` after Run 1 and `4` after Run 2 (`duplicate_side_effects: 0`). Saved to `traces/trace_04_double_run_idempotency.json`.
3. **HITL Gate (`proof-hitl-03`):** Paused at `review`, persisted to SQLite, resumed upon approval to `completed` (extracted `invoice_number: "INV-2026-4402"`, `total_amount: 4850.0`). Saved to `traces/trace_02_hitl_approval.json`.
4. **Saga Rollback (`proof-saga-04`):** `notify` dead-lettered -> `post_to_ledger` compensated (`action: void_ledger_entry`, `status: reversed`). Saved to `traces/trace_03_saga_compensation.json`.
5. **Summary Transcripts:** See [`docs/TRANSCRIPTS.md`](TRANSCRIPTS.md).
