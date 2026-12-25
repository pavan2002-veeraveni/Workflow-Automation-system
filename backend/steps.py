"""
steps.py - 7-Step Invoice Intake & Payment Processing Workflow.
- Parallel branches: `validate_schema` and `check_vendor` run concurrently after `ingest`.
- Exactly ONE justified Agentic step: `classify` (unstructured invoice text -> category + total).
- Exactly ONE Human-in-the-Loop gate: `review` (pauses before irreversible financial posting).
- All side-effecting steps (`post_to_ledger`, `notify`) are idempotent and support Saga compensation.
"""
import pathlib
import random
import time

from agent_runtime import DocumentAgent
from engine import Step, DEFAULT_DB_PATH
from idempotent import once, mark_compensated, DEFAULT_LEDGER_PATH

APPROVED_VENDORS = {"acme cloud", "globex software", "initech consulting", "soylent hardware", "wayne enterprise"}


def ingest_document(ctx: dict) -> dict:
    text = ctx.get("document_text")
    if not text and ctx.get("path"):
        text = pathlib.Path(ctx["path"]).read_text(encoding="utf-8")
    if not text:
        raise ValueError("No document_text or path provided")
    return {"text": text, "char_count": len(text)}


def validate_schema(ctx: dict) -> dict:
    text = ctx["ingest"]["text"]
    if len(text.strip()) < 20:
        raise ValueError("Document too short to be a valid invoice")
    # Optional chaos hook for mid-run crash simulation
    if ctx.get("sleep_after_validate"):
        time.sleep(float(ctx["sleep_after_validate"]))
    return {"ok": True, "length": len(text)}


def check_vendor(ctx: dict) -> dict:
    text_lower = ctx["ingest"]["text"].lower()
    matched = next((v for v in APPROVED_VENDORS if v in text_lower), "unregistered_vendor")
    return {"vendor": matched, "approved_vendor": matched != "unregistered_vendor"}


def classify_document(ctx: dict) -> dict:
    # Optional fault injection for 30-run reliability benchmark
    fail_rate = ctx.get("inject_classify_fail_rate", 0.0)
    if fail_rate > 0 and random.random() < fail_rate:
        raise RuntimeError("Transient LLM extraction timeout (simulated)")

    agent = DocumentAgent(
        goal="Classify the invoice category and extract the total monetary amount.",
        max_steps=6,
    )
    return agent.run(ctx["ingest"]["text"][:3000])


def review_gate(ctx: dict) -> dict:
    return {
        "reviewed": True,
        "approved_by": ctx.get("approved_by", "human_operator"),
        "category": ctx["classify"]["category"],
        "total_amount": ctx["classify"]["total_amount"],
    }


def post_to_ledger(ctx: dict) -> dict:
    payload = {
        "run_id": ctx["run_id"],
        "invoice_number": ctx["classify"]["invoice_number"],
        "category": ctx["classify"]["category"],
        "total_amount": ctx["classify"]["total_amount"],
        "vendor": ctx["check_vendor"]["vendor"],
    }
    ledger_path = ctx.get("_ledger_path", DEFAULT_LEDGER_PATH)
    db_path = ctx.get("_db_path", DEFAULT_DB_PATH)
    return once(
        step="post_to_ledger",
        payload=payload,
        effect=lambda p: {"posted": True, "entry_id": f"LED-{p['invoice_number']}", **p},
        run_id=ctx["run_id"],
        ledger_path=ledger_path,
        db_path=db_path,
    )


def compensate_ledger(ctx: dict, step_output: dict) -> dict:
    key = step_output.get("key")
    ledger_path = ctx.get("_ledger_path", DEFAULT_LEDGER_PATH)
    db_path = ctx.get("_db_path", DEFAULT_DB_PATH)
    if key:
        return mark_compensated(
            key=key,
            compensation_result={"action": "void_ledger_entry", "status": "reversed"},
            ledger_path=ledger_path,
            db_path=db_path,
        )
    return {"action": "noop", "reason": "no_key"}


def notify_stakeholders(ctx: dict) -> dict:
    if ctx.get("inject_notify_dead_letter"):
        raise ConnectionError("SMTP/Webhook gateway unreachable (simulated dead-letter)")

    payload = {
        "run_id": ctx["run_id"],
        "invoice_number": ctx["classify"]["invoice_number"],
        "total_amount": ctx["classify"]["total_amount"],
    }
    ledger_path = ctx.get("_ledger_path", DEFAULT_LEDGER_PATH)
    db_path = ctx.get("_db_path", DEFAULT_DB_PATH)
    return once(
        step="notify",
        payload=payload,
        effect=lambda p: {"sent": True, "channel": "finance-alerts", **p},
        run_id=ctx["run_id"],
        ledger_path=ledger_path,
        db_path=db_path,
    )


def build_invoice_workflow(classify_retries: int = 4) -> list[Step]:
    return [
        Step(
            id="ingest",
            handler=ingest_document,
            depends_on=[],
            retries=1,
            step_type="rule",
            description="Deterministic document ingestion",
        ),
        Step(
            id="validate_schema",
            handler=validate_schema,
            depends_on=["ingest"],
            retries=1,
            step_type="rule",
            description="Deterministic length & format validation (parallel)",
        ),
        Step(
            id="check_vendor",
            handler=check_vendor,
            depends_on=["ingest"],
            retries=1,
            step_type="rule",
            description="Deterministic approved-vendor lookup (parallel)",
        ),
        Step(
            id="classify",
            handler=classify_document,
            depends_on=["validate_schema", "check_vendor"],
            retries=classify_retries,
            step_type="agent",
            description="Agentic classification & amount extraction from messy text",
        ),
        Step(
            id="review",
            handler=review_gate,
            depends_on=["classify"],
            retries=0,
            requires_approval=True,
            step_type="hitl",
            description="Human-in-the-loop approval gate before financial posting",
        ),
        Step(
            id="post_to_ledger",
            handler=post_to_ledger,
            depends_on=["review"],
            retries=2,
            compensate=compensate_ledger,
            step_type="rule",
            description="Idempotent financial ledger posting (Saga-reversible)",
        ),
        Step(
            id="notify",
            handler=notify_stakeholders,
            depends_on=["post_to_ledger"],
            retries=1,
            step_type="rule",
            description="Idempotent finance stakeholder notification",
        ),
    ]
