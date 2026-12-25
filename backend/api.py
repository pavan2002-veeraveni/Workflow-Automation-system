"""
api.py - FastAPI Backend for the Executable Workflow Automation System.
Exposes REST endpoints for Auth/RBAC, DAG runs, HITL approval, Chaos/Proofs, Ledger, and Observability.
"""
import uuid
from typing import Optional
from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import auth
import engine
import idempotent
import observability
from steps import build_invoice_workflow

app = FastAPI(title="Topic 11 - Executable Workflow Automation API", version="1.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

engine.init_db()
observability.init_events_db()
idempotent.init_ledger_db()
auth.init_auth_db()

# In-memory cache of run contexts so HITL approve/resume can restore input payload cleanly
_RUN_CONTEXTS: dict[str, dict] = {}


# ---------------------------------------------------------------------------
# Request Models
# ---------------------------------------------------------------------------
class RegisterRequest(BaseModel):
    username: str
    password: str


class LoginRequest(BaseModel):
    username: str
    password: str


class RoleUpdateRequest(BaseModel):
    role: str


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
    approved_by: Optional[str] = None  # Ignored server-side; authenticated username is always used


# ---------------------------------------------------------------------------
# Authentication & RBAC Dependencies
# ---------------------------------------------------------------------------
def get_current_user(authorization: Optional[str] = Header(default=None)) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = authorization[7:].strip()
    try:
        payload = auth.decode_access_token(token, db_path=engine.DEFAULT_DB_PATH)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid authentication token: {exc}",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user = auth.get_user_by_id(payload.get("sub", ""), db_path=engine.DEFAULT_DB_PATH)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or inactive",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def require_permission(permission: str):
    def _checker(request: Request, user: dict = Depends(get_current_user)) -> dict:
        if not auth.has_permission(user["role"], permission):
            auth.record_audit(
                action=f"denied:{permission}",
                resource=f"{request.method} {request.url.path}",
                allowed=False,
                username=user["username"],
                role=user["role"],
                detail=f"Missing required permission '{permission}'",
                db_path=engine.DEFAULT_DB_PATH,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Forbidden: role '{user['role']}' lacks permission '{permission}'",
            )
        return user

    return _checker


# ---------------------------------------------------------------------------
# Public Health & Auth Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/auth/register", status_code=status.HTTP_201_CREATED)
def register(req: RegisterRequest):
    try:
        # Always assign lowest-privilege role on self-registration (no privilege escalation)
        user = auth.create_user(req.username, req.password, role="viewer", db_path=engine.DEFAULT_DB_PATH)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    token = auth.create_access_token(
        user["id"], user["username"], user["role"], db_path=engine.DEFAULT_DB_PATH
    )
    auth.record_audit(
        action="auth:register",
        resource="/api/auth/register",
        allowed=True,
        username=user["username"],
        role=user["role"],
        detail="Self-registered with default 'viewer' role",
        db_path=engine.DEFAULT_DB_PATH,
    )
    return {"access_token": token, "token_type": "bearer", "user": user}


@app.post("/api/auth/login")
def login(req: LoginRequest):
    user = auth.authenticate_user(req.username, req.password, db_path=engine.DEFAULT_DB_PATH)
    if not user:
        auth.record_audit(
            action="auth:login",
            resource="/api/auth/login",
            allowed=False,
            username=req.username.strip().lower(),
            role=None,
            detail="Invalid credentials",
            db_path=engine.DEFAULT_DB_PATH,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = auth.create_access_token(
        user["id"], user["username"], user["role"], db_path=engine.DEFAULT_DB_PATH
    )
    auth.record_audit(
        action="auth:login",
        resource="/api/auth/login",
        allowed=True,
        username=user["username"],
        role=user["role"],
        detail="Login succeeded",
        db_path=engine.DEFAULT_DB_PATH,
    )
    return {"access_token": token, "token_type": "bearer", "user": user}


@app.get("/api/auth/me")
def me(user: dict = Depends(get_current_user)):
    return user


# ---------------------------------------------------------------------------
# Admin RBAC Management & Audit Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/auth/users")
def get_users(user: dict = Depends(require_permission("users:manage"))):
    return auth.list_users(db_path=engine.DEFAULT_DB_PATH)


@app.patch("/api/auth/users/{user_id}/role")
def change_user_role(
    user_id: str,
    req: RoleUpdateRequest,
    actor: dict = Depends(require_permission("users:manage")),
):
    try:
        updated = auth.update_user_role(
            user_id=user_id,
            new_role=req.role,
            actor_user_id=actor["id"],
            db_path=engine.DEFAULT_DB_PATH,
        )
    except KeyError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    auth.record_audit(
        action="users:role_update",
        resource=f"/api/auth/users/{user_id}/role",
        allowed=True,
        username=actor["username"],
        role=actor["role"],
        detail=f"Updated {updated['username']} role to '{updated['role']}'",
        db_path=engine.DEFAULT_DB_PATH,
    )
    return updated


@app.get("/api/auth/audit")
def get_audit_logs(limit: int = 100, user: dict = Depends(require_permission("audit:read"))):
    return auth.list_audit_logs(limit=limit, db_path=engine.DEFAULT_DB_PATH)


# ---------------------------------------------------------------------------
# Workflow, HITL, Ledger & Observability Endpoints (RBAC Protected)
# ---------------------------------------------------------------------------
@app.get("/api/workflow/definition")
def workflow_definition(user: dict = Depends(require_permission("workflow:read"))):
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
def start_run(req: StartRunRequest, user: dict = Depends(require_permission("runs:create"))):
    if req.auto_approve and not auth.has_permission(user["role"], "runs:auto_approve"):
        auth.record_audit(
            action="denied:runs:auto_approve",
            resource="POST /api/runs",
            allowed=False,
            username=user["username"],
            role=user["role"],
            detail="Attempted auto_approve without permission",
            db_path=engine.DEFAULT_DB_PATH,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Forbidden: role '{user['role']}' lacks permission 'runs:auto_approve'",
        )
    if req.inject_notify_dead_letter and not auth.has_permission(user["role"], "runs:chaos"):
        auth.record_audit(
            action="denied:runs:chaos",
            resource="POST /api/runs",
            allowed=False,
            username=user["username"],
            role=user["role"],
            detail="Attempted Saga fault injection without permission",
            db_path=engine.DEFAULT_DB_PATH,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Forbidden: role '{user['role']}' lacks permission 'runs:chaos'",
        )

    run_id = req.run_id or f"run-{uuid.uuid4().hex[:8]}"
    ctx = {
        "document_text": req.document_text,
        "inject_notify_dead_letter": req.inject_notify_dead_letter,
        "triggered_by": user["username"],
        "_ledger_path": idempotent.DEFAULT_LEDGER_PATH,
    }
    if req.auto_approve:
        ctx["approved:review"] = True
        ctx["approved_by"] = f"auto_policy:{user['username']}"
    _RUN_CONTEXTS[run_id] = ctx
    result = engine.run_workflow(
        run_id,
        build_invoice_workflow(),
        ctx,
        db_path=engine.DEFAULT_DB_PATH,
        events_path=observability.DEFAULT_EVENTS_PATH,
    )
    auth.record_audit(
        action="runs:chaos" if req.inject_notify_dead_letter else "runs:create",
        resource=f"POST /api/runs ({run_id})",
        allowed=True,
        username=user["username"],
        role=user["role"],
        detail=f"status={result['status']} auto_approve={req.auto_approve}",
        db_path=engine.DEFAULT_DB_PATH,
    )
    return {
        "run_id": run_id,
        "status": result["status"],
        "details": engine.get_run_details(run_id, db_path=engine.DEFAULT_DB_PATH),
    }


@app.get("/api/runs")
def get_runs(user: dict = Depends(require_permission("runs:read"))):
    return engine.list_runs(db_path=engine.DEFAULT_DB_PATH)


@app.get("/api/runs/{run_id}")
def get_run(run_id: str, user: dict = Depends(require_permission("runs:read"))):
    details = engine.get_run_details(run_id, db_path=engine.DEFAULT_DB_PATH)
    if not details:
        raise HTTPException(status_code=404, detail="Run not found")
    return details


@app.post("/api/runs/{run_id}/resume")
def resume_run(run_id: str, user: dict = Depends(require_permission("runs:resume"))):
    details = engine.get_run_details(run_id, db_path=engine.DEFAULT_DB_PATH)
    if not details:
        raise HTTPException(status_code=404, detail="Run not found")
    ctx = _RUN_CONTEXTS.get(run_id, {"document_text": details["input_payload"].get("document_preview", "")})
    ctx["_ledger_path"] = idempotent.DEFAULT_LEDGER_PATH
    result = engine.run_workflow(
        run_id,
        build_invoice_workflow(),
        ctx,
        db_path=engine.DEFAULT_DB_PATH,
        events_path=observability.DEFAULT_EVENTS_PATH,
    )
    auth.record_audit(
        action="runs:resume",
        resource=f"POST /api/runs/{run_id}/resume",
        allowed=True,
        username=user["username"],
        role=user["role"],
        detail=f"status={result['status']}",
        db_path=engine.DEFAULT_DB_PATH,
    )
    return {
        "run_id": run_id,
        "status": result["status"],
        "details": engine.get_run_details(run_id, db_path=engine.DEFAULT_DB_PATH),
    }


@app.post("/api/runs/{run_id}/approve/{step_id}")
def approve_step(
    run_id: str,
    step_id: str,
    req: ApproveRequest,
    user: dict = Depends(require_permission("runs:approve")),
):
    details = engine.get_run_details(run_id, db_path=engine.DEFAULT_DB_PATH)
    if not details:
        raise HTTPException(status_code=404, detail="Run not found")
    if not req.approved:
        auth.record_audit(
            action="runs:reject",
            resource=f"POST /api/runs/{run_id}/approve/{step_id}",
            allowed=True,
            username=user["username"],
            role=user["role"],
            detail="Rejected HITL gate",
            db_path=engine.DEFAULT_DB_PATH,
        )
        return {"run_id": run_id, "status": "rejected", "step_id": step_id}
    ctx = _RUN_CONTEXTS.get(run_id, {"document_text": details["input_payload"].get("document_preview", "")})
    ctx[f"approved:{step_id}"] = True
    ctx["_ledger_path"] = idempotent.DEFAULT_LEDGER_PATH
    # Always attribute approval to the authenticated actor, ignoring client-supplied approved_by
    ctx["approved_by"] = user["username"]
    result = engine.run_workflow(
        run_id,
        build_invoice_workflow(),
        ctx,
        db_path=engine.DEFAULT_DB_PATH,
        events_path=observability.DEFAULT_EVENTS_PATH,
    )
    auth.record_audit(
        action="runs:approve",
        resource=f"POST /api/runs/{run_id}/approve/{step_id}",
        allowed=True,
        username=user["username"],
        role=user["role"],
        detail=f"Approved HITL gate; status={result['status']}",
        db_path=engine.DEFAULT_DB_PATH,
    )
    return {
        "run_id": run_id,
        "status": result["status"],
        "details": engine.get_run_details(run_id, db_path=engine.DEFAULT_DB_PATH),
    }


@app.get("/api/ledger")
def get_ledger(user: dict = Depends(require_permission("ledger:read"))):
    return idempotent.get_all_side_effects(db_path=engine.DEFAULT_DB_PATH)


@app.get("/api/observability/events")
def get_events(limit: int = 200, user: dict = Depends(require_permission("observability:read"))):
    return observability.read_events(events_path=observability.DEFAULT_EVENTS_PATH, limit=limit)


@app.get("/api/observability/metrics")
def get_metrics(user: dict = Depends(require_permission("observability:read"))):
    events = observability.read_events(events_path=observability.DEFAULT_EVENTS_PATH, limit=5000)
    return observability.compute_reliability_metrics(events)
