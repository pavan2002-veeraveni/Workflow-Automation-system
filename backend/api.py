"""
api.py - FastAPI Backend for the Executable Workflow Automation System.
Exposes REST endpoints for DAG runs, HITL approval, Chaos/Proofs, Ledger, and Observability.
"""
import uuid
from typing import Optional
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from engine import run_workflow, get_run_details, list_runs, init_db
from idempotent import get_all_side_effects, init_ledger_db
from observability import read_events, compute_reliability_metrics, init_events_db
from steps import build_invoice_workflow

app = FastAPI(title="Topic 11 - Executable Workflow Automation API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

init_db()
init_events_db()
init_ledger_db()

# In-memory cache of run contexts so HITL approve/resume can restore input payload cleanly
_RUN_CONTEXTS: dict[str, dict] = {}


class StartRunRequest(BaseModel):
    run_id: Optional[str] = None
    document_text: str = (
        "INVOICE #INV-2026-0891\nVendor: Acme Cloud Services\n"
        "Description: Monthly GPU Compute & Hosting Cluster\nTotal Amount Due: $4,250.00"
    )
    auto_approve: bool = False
    inject_notify_dead_letter: bool = False


class ApproveRequest(BaseModel):
    approved: bool = True
    approved_by: str = "finance_manager"


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/workflow/definition")
def workflow_definition():
    wf = build_invoice_workflow()
    return [
        {
            "id": s.id,
            "depends_on": s.depends_on,
            "retries": s.retries,
            "requires_approval": s.requires_approval,
            "step_type": s.step_type,
            "has_compensation": s.compensate is not None,
            "description": s.description,
        }
        for s in wf
    ]


@app.post("/api/runs")
def start_run(req: StartRunRequest):
    run_id = req.run_id or f"run-{uuid.uuid4().hex[:8]}"
    ctx = {
        "document_text": req.document_text,
        "inject_notify_dead_letter": req.inject_notify_dead_letter,
    }
    if req.auto_approve:
        ctx["approved:review"] = True
        ctx["approved_by"] = "auto_policy"
    _RUN_CONTEXTS[run_id] = ctx
    result = run_workflow(run_id, build_invoice_workflow(), ctx)
    return {
        "run_id": run_id,
        "status": result["status"],
        "details": get_run_details(run_id),
    }


@app.get("/api/runs")
def get_runs():
    return list_runs()


@app.get("/api/runs/{run_id}")
def get_run(run_id: str):
    details = get_run_details(run_id)
    if not details:
        raise HTTPException(status_code=404, detail="Run not found")
    return details


@app.post("/api/runs/{run_id}/resume")
def resume_run(run_id: str):
    details = get_run_details(run_id)
    if not details:
        raise HTTPException(status_code=404, detail="Run not found")
    ctx = _RUN_CONTEXTS.get(run_id, {"document_text": details["input_payload"].get("document_preview", "")})
    result = run_workflow(run_id, build_invoice_workflow(), ctx)
    return {"run_id": run_id, "status": result["status"], "details": get_run_details(run_id)}


@app.post("/api/runs/{run_id}/approve/{step_id}")
def approve_step(run_id: str, step_id: str, req: ApproveRequest):
    details = get_run_details(run_id)
    if not details:
        raise HTTPException(status_code=404, detail="Run not found")
    if not req.approved:
        return {"run_id": run_id, "status": "rejected", "step_id": step_id}
    ctx = _RUN_CONTEXTS.get(run_id, {"document_text": details["input_payload"].get("document_preview", "")})
    ctx[f"approved:{step_id}"] = True
    ctx["approved_by"] = req.approved_by
    result = run_workflow(run_id, build_invoice_workflow(), ctx)
    return {"run_id": run_id, "status": result["status"], "details": get_run_details(run_id)}


@app.get("/api/ledger")
def get_ledger():
    return get_all_side_effects()


@app.get("/api/observability/events")
def get_events(limit: int = 200):
    return read_events(limit=limit)


@app.get("/api/observability/metrics")
def get_metrics():
    events = read_events(limit=5000)
    return compute_reliability_metrics(events)
