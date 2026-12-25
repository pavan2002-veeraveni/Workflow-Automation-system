# Execution Transcripts (Tasks 1–3 & Stretch Task)

Generated automatically by `python backend/scripts/run_proofs.py`.

## 1. Crash & Resume Transcript (Task 1)
- **Run ID:** `proof-crash-resume-01`
- **Completed before `SIGKILL`:** `['check_vendor', 'ingest']`
- **Skipped on resume (loaded from SQLite):** `['ingest', 'check_vendor']`
- **Final status:** `completed`
- **Full JSON trace:** [`traces/trace_01_crash_resume.json`](../traces/trace_01_crash_resume.json)

## 2. Double-Run Idempotency Transcript (Task 2)
- **Run ID:** `proof-idempotency-02`
- **Run 1 status:** `completed` → Ledger entries: `4`
- **Run 2 status (same `run_id`):** `completed` → Ledger entries: `4`
- **Duplicate side effects:** `0`
- **Full JSON trace:** [`traces/trace_04_double_run_idempotency.json`](../traces/trace_04_double_run_idempotency.json)

## 3. Human-in-the-Loop Pause, Approve & Resume Transcript (Task 3)
- **Run ID:** `proof-hitl-03`
- **Initial run paused status:** `awaiting_approval` at step `review`
- **Approval action:** `approved:review = True`, `approved_by = "cfo_reviewer"`
- **Resumed run final status:** `completed`
- **Agent extraction reviewed before approval:**
```json
{
  "category": "CLOUD_INFRASTRUCTURE",
  "total_amount": 4850.0,
  "currency": "USD",
  "invoice_number": "INV-2026-4402",
  "confidence": 0.94,
  "agent_mode": "deterministic_local_agent",
  "steps_taken": 4,
  "trace": [
    {
      "step": 1,
      "action": "normalize_text",
      "chars": 137
    },
    {
      "step": 2,
      "action": "classify_category",
      "category": "CLOUD_INFRASTRUCTURE"
    },
    {
      "step": 3,
      "action": "extract_amount",
      "amount": 4850.0
    },
    {
      "step": 4,
      "action": "extract_invoice_id",
      "invoice_number": "INV-2026-4402"
    }
  ]
}
```
- **Full JSON trace:** [`traces/trace_02_hitl_approval.json`](../traces/trace_02_hitl_approval.json)

## 4. Saga Compensation Rollback Transcript (Stretch Task)
- **Run ID:** `proof-saga-04`
- **Failed step (dead-letter):** `notify`
- **Final run status:** `compensated`
- **Compensations executed (reverse topological order):**
```json
[
  {
    "step": "post_to_ledger",
    "result": {
      "compensated": true,
      "key": "c31d520d49bcc7e6f3e6",
      "compensation_result": {
        "action": "void_ledger_entry",
        "status": "reversed"
      }
    }
  }
]
```
- **Full JSON trace:** [`traces/trace_03_saga_compensation.json`](../traces/trace_03_saga_compensation.json)
