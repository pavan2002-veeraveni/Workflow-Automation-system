"""
engine.py - Resumable, Parallel DAG Workflow Engine with Retries, HITL Gates,
Structured Observability, and Saga Compensating Transactions.
"""
import json
import os
import pathlib
import sqlite3
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from observability import emit_event, init_events_db, DEFAULT_EVENTS_PATH

_DB_LOCK = threading.Lock()
_DEFAULT_LOCAL_DB = pathlib.Path("/tmp/runs.db") if os.getenv("VERCEL") else (pathlib.Path(__file__).resolve().parent / "runs.db")
DEFAULT_DB_PATH = pathlib.Path(os.getenv("WORKFLOW_DB_PATH", str(_DEFAULT_LOCAL_DB)))


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db(db_path: pathlib.Path = DEFAULT_DB_PATH) -> None:
    db_path = pathlib.Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with _DB_LOCK:
        conn = sqlite3.connect(str(db_path), check_same_thread=False)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS runs (
                run_id TEXT PRIMARY KEY,
                workflow_name TEXT,
                status TEXT,
                input_payload TEXT,
                created_at TEXT,
                updated_at TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS step_state (
                run_id TEXT,
                step TEXT,
                status TEXT,
                output TEXT,
                attempts INTEGER,
                duration_ms REAL,
                idempotency_key TEXT,
                updated_at TEXT,
                PRIMARY KEY (run_id, step)
            )
        """)
        conn.commit()
        conn.close()
    init_events_db(db_path)


@dataclass
class Step:
    id: str
    handler: Callable[[dict], dict]
    depends_on: list[str] = field(default_factory=list)
    retries: int = 2
    backoff_base: float = 0.05  # fast exponential backoff for demos/benchmarks
    requires_approval: bool = False
    compensate: Optional[Callable[[dict, dict], dict]] = None
    step_type: str = "rule"  # "rule" | "agent" | "hitl"
    description: str = ""


def _upsert_run(
    run_id: str,
    status: str,
    workflow_name: str = "invoice_intake",
    input_payload: Optional[dict] = None,
    db_path: pathlib.Path = DEFAULT_DB_PATH,
) -> None:
    now = _utc_now()
    with _DB_LOCK:
        conn = sqlite3.connect(str(db_path), check_same_thread=False)
        existing = conn.execute("SELECT created_at, input_payload FROM runs WHERE run_id=?", (run_id,)).fetchone()
        created_at = existing[0] if existing else now
        payload_str = (
            json.dumps(input_payload, default=str)
            if input_payload is not None
            else (existing[1] if existing else "{}")
        )
        conn.execute(
            """INSERT OR REPLACE INTO runs
               (run_id, workflow_name, status, input_payload, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (run_id, workflow_name, status, payload_str, created_at, now),
        )
        conn.commit()
        conn.close()


def get_step_state(run_id: str, step_id: str, db_path: pathlib.Path = DEFAULT_DB_PATH):
    with _DB_LOCK:
        conn = sqlite3.connect(str(db_path), check_same_thread=False)
        row = conn.execute(
            "SELECT status, output, attempts, duration_ms, idempotency_key FROM step_state WHERE run_id=? AND step=?",
            (run_id, step_id),
        ).fetchone()
        conn.close()
    if not row:
        return None
    return {
        "status": row[0],
        "output": json.loads(row[1]) if row[1] else {},
        "attempts": row[2],
        "duration_ms": row[3],
        "idempotency_key": row[4],
    }


def put_step_state(
    run_id: str,
    step_id: str,
    status: str,
    output: dict,
    attempts: int,
    duration_ms: float = 0.0,
    idempotency_key: Optional[str] = None,
    db_path: pathlib.Path = DEFAULT_DB_PATH,
) -> None:
    with _DB_LOCK:
        conn = sqlite3.connect(str(db_path), check_same_thread=False)
        conn.execute(
            """INSERT OR REPLACE INTO step_state
               (run_id, step, status, output, attempts, duration_ms, idempotency_key, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                run_id,
                step_id,
                status,
                json.dumps(output, default=str),
                attempts,
                round(duration_ms, 2),
                idempotency_key,
                _utc_now(),
            ),
        )
        conn.commit()
        conn.close()


def topological_levels(steps: list[Step]) -> list[list[Step]]:
    """
    Group steps into topological execution levels.
    Steps in the same level have all dependencies satisfied and can run in parallel.
    Raises ValueError on cycles or missing dependencies.
    """
    step_map = {s.id: s for s in steps}
    for s in steps:
        for dep in s.depends_on:
            if dep not in step_map:
                raise ValueError(f"Step '{s.id}' depends on unknown step '{dep}'")

    done: set[str] = set()
    levels: list[list[Step]] = []
    remaining = list(steps)

    while remaining:
        ready = [s for s in remaining if set(s.depends_on) <= done]
        if not ready:
            raise ValueError("Cycle detected in DAG workflow")
        levels.append(ready)
        for s in ready:
            done.add(s.id)
        remaining = [s for s in remaining if s.id not in done]

    return levels


def _run_compensations(
    run_id: str,
    completed_steps: list[Step],
    ctx: dict,
    db_path: pathlib.Path,
    events_path: pathlib.Path,
) -> list[dict]:
    """Saga pattern: undo completed side-effecting steps in reverse topological order."""
    compensations = []
    for step in reversed(completed_steps):
        if step.compensate is not None:
            t0 = time.perf_counter()
            step_out = ctx.get(step.id, {})
            comp_res = step.compensate(ctx, step_out)
            dur = (time.perf_counter() - t0) * 1000.0
            put_step_state(
                run_id, step.id, "compensated",
                {"original": step_out, "compensation": comp_res},
                attempts=1, duration_ms=dur,
                idempotency_key=step_out.get("key") if isinstance(step_out, dict) else None,
                db_path=db_path,
            )
            emit_event(
                run_id=run_id,
                step=step.id,
                status="compensated",
                attempt=1,
                duration_ms=dur,
                idempotency_key=step_out.get("key") if isinstance(step_out, dict) else None,
                metadata={"compensation": comp_res},
                events_path=events_path,
                db_path=db_path,
            )
            compensations.append({"step": step.id, "result": comp_res})
    return compensations


def _execute_single_step(
    run_id: str,
    step: Step,
    ctx: dict,
    db_path: pathlib.Path,
    events_path: pathlib.Path,
) -> tuple[str, dict]:
    """Execute one step with retries, exponential backoff, and structured observability."""
    state = get_step_state(run_id, step.id, db_path=db_path)
    if state and state["status"] == "done":
        emit_event(
            run_id=run_id, step=step.id, status="skipped", attempt=0,
            duration_ms=0.0, idempotency_key=state.get("idempotency_key"),
            metadata={"reason": "already_done"}, events_path=events_path, db_path=db_path,
        )
        return "done", state["output"]

    if step.requires_approval and not ctx.get(f"approved:{step.id}"):
        put_step_state(run_id, step.id, "awaiting_approval", {"pending": True}, attempts=0, db_path=db_path)
        emit_event(
            run_id=run_id, step=step.id, status="awaiting_approval", attempt=0,
            duration_ms=0.0, metadata={"gate": True}, events_path=events_path, db_path=db_path,
        )
        return "awaiting_approval", {"pending": True}

    for attempt in range(1, step.retries + 2):
        t0 = time.perf_counter()
        try:
            result = step.handler(ctx)
            dur = (time.perf_counter() - t0) * 1000.0
            idem_key = result.get("key") if isinstance(result, dict) else None
            put_step_state(
                run_id, step.id, "done", result, attempts=attempt,
                duration_ms=dur, idempotency_key=idem_key, db_path=db_path,
            )
            emit_event(
                run_id=run_id, step=step.id, status="done", attempt=attempt,
                duration_ms=dur, idempotency_key=idem_key,
                events_path=events_path, db_path=db_path,
            )
            return "done", result
        except Exception as exc:
            dur = (time.perf_counter() - t0) * 1000.0
            if attempt == step.retries + 1:
                err_payload = {"error": str(exc), "trace": traceback.format_exc()[-400:]}
                put_step_state(
                    run_id, step.id, "dead_letter", err_payload, attempts=attempt,
                    duration_ms=dur, db_path=db_path,
                )
                emit_event(
                    run_id=run_id, step=step.id, status="dead_letter", attempt=attempt,
                    duration_ms=dur, metadata={"error": str(exc)},
                    events_path=events_path, db_path=db_path,
                )
                return "dead_letter", err_payload
            else:
                emit_event(
                    run_id=run_id, step=step.id, status="retry", attempt=attempt,
                    duration_ms=dur, metadata={"error": str(exc)},
                    events_path=events_path, db_path=db_path,
                )
                time.sleep(step.backoff_base * (2 ** (attempt - 1)))

    return "dead_letter", {"error": "unknown"}


def run_workflow(
    run_id: str,
    steps: list[Step],
    ctx: dict,
    db_path: pathlib.Path = DEFAULT_DB_PATH,
    events_path: pathlib.Path = DEFAULT_EVENTS_PATH,
    workflow_name: str = "invoice_intake",
) -> dict:
    """
    Execute a DAG workflow level-by-level with parallel execution within each level,
    persisting state to SQLite, pausing on approval gates, and running Saga
    compensations if any step dead-letters.
    """
    init_db(db_path)
    ctx["run_id"] = run_id
    ctx["_db_path"] = db_path
    _upsert_run(run_id, "running", workflow_name=workflow_name, input_payload={"document_preview": str(ctx.get("document_text", ""))[:200]}, db_path=db_path)

    levels = topological_levels(steps)
    completed_steps: list[Step] = []

    for level in levels:
        if len(level) == 1:
            step = level[0]
            status, output = _execute_single_step(run_id, step, ctx, db_path, events_path)
            ctx[step.id] = output
            if status == "awaiting_approval":
                _upsert_run(run_id, "awaiting_approval", workflow_name=workflow_name, db_path=db_path)
                return {"run_id": run_id, "status": "awaiting_approval", "paused_at": step.id, "ctx": ctx}
            if status == "dead_letter":
                comps = _run_compensations(run_id, completed_steps, ctx, db_path, events_path)
                final_status = "compensated" if comps else "dead_letter"
                _upsert_run(run_id, final_status, workflow_name=workflow_name, db_path=db_path)
                return {"run_id": run_id, "status": final_status, "failed_at": step.id, "compensations": comps, "ctx": ctx}
            completed_steps.append(step)
        else:
            # Parallel execution for independent steps in the same topological level
            level_results: dict[str, tuple[str, dict]] = {}
            with ThreadPoolExecutor(max_workers=len(level)) as pool:
                future_map = {
                    pool.submit(_execute_single_step, run_id, s, dict(ctx), db_path, events_path): s
                    for s in level
                }
                for fut in as_completed(future_map):
                    s = future_map[fut]
                    level_results[s.id] = fut.result()

            for s in level:
                status, output = level_results[s.id]
                ctx[s.id] = output
                if status == "awaiting_approval":
                    _upsert_run(run_id, "awaiting_approval", workflow_name=workflow_name, db_path=db_path)
                    return {"run_id": run_id, "status": "awaiting_approval", "paused_at": s.id, "ctx": ctx}
                if status == "dead_letter":
                    comps = _run_compensations(run_id, completed_steps, ctx, db_path, events_path)
                    final_status = "compensated" if comps else "dead_letter"
                    _upsert_run(run_id, final_status, workflow_name=workflow_name, db_path=db_path)
                    return {"run_id": run_id, "status": final_status, "failed_at": s.id, "compensations": comps, "ctx": ctx}
                completed_steps.append(s)

    _upsert_run(run_id, "completed", workflow_name=workflow_name, db_path=db_path)
    return {"run_id": run_id, "status": "completed", "ctx": ctx}


def get_run_details(run_id: str, db_path: pathlib.Path = DEFAULT_DB_PATH) -> Optional[dict]:
    init_db(db_path)
    with _DB_LOCK:
        conn = sqlite3.connect(str(db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        run_row = conn.execute("SELECT * FROM runs WHERE run_id=?", (run_id,)).fetchone()
        if not run_row:
            conn.close()
            return None
        step_rows = conn.execute("SELECT * FROM step_state WHERE run_id=?", (run_id,)).fetchall()
        event_rows = conn.execute("SELECT * FROM events WHERE run_id=? ORDER BY id ASC", (run_id,)).fetchall()
        conn.close()

    steps_out = {}
    for r in step_rows:
        d = dict(r)
        d["output"] = json.loads(d["output"]) if d["output"] else {}
        steps_out[d["step"]] = d

    events_out = []
    for r in event_rows:
        d = dict(r)
        d["metadata"] = json.loads(d["metadata"]) if d["metadata"] else {}
        events_out.append(d)

    run_dict = dict(run_row)
    run_dict["input_payload"] = json.loads(run_dict["input_payload"]) if run_dict["input_payload"] else {}
    run_dict["steps"] = steps_out
    run_dict["events"] = events_out
    return run_dict


def list_runs(db_path: pathlib.Path = DEFAULT_DB_PATH, limit: int = 50) -> list[dict]:
    init_db(db_path)
    with _DB_LOCK:
        conn = sqlite3.connect(str(db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM runs ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
        conn.close()
    return [dict(r) for r in rows]
