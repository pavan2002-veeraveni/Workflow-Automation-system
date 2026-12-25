"""
observability.py - Structured JSONL Event Emitter & Reliability Metrics Calculator.
"""
import json
import math
import os
import pathlib
import sqlite3
import threading
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Optional

_LOCK = threading.Lock()
_BACKEND_DIR = pathlib.Path(__file__).resolve().parent
_DEFAULT_LOCAL_EVENTS = pathlib.Path("/tmp/events.jsonl") if os.getenv("VERCEL") else (_BACKEND_DIR.parent / "events.jsonl")
_DEFAULT_LOCAL_DB = pathlib.Path("/tmp/runs.db") if os.getenv("VERCEL") else (_BACKEND_DIR / "runs.db")
DEFAULT_EVENTS_PATH = pathlib.Path(os.getenv("WORKFLOW_EVENTS_PATH", str(_DEFAULT_LOCAL_EVENTS)))
DEFAULT_DB_PATH = pathlib.Path(os.getenv("WORKFLOW_DB_PATH", str(_DEFAULT_LOCAL_DB)))


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_events_db(db_path: pathlib.Path = DEFAULT_DB_PATH) -> None:
    db_path = pathlib.Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT,
            step TEXT,
            status TEXT,
            attempt INTEGER,
            duration_ms REAL,
            idempotency_key TEXT,
            timestamp TEXT,
            metadata TEXT
        )
    """)
    conn.commit()
    conn.close()


def emit_event(
    run_id: str,
    step: str,
    status: str,
    attempt: int = 0,
    duration_ms: float = 0.0,
    idempotency_key: Optional[str] = None,
    metadata: Optional[dict[str, Any]] = None,
    events_path: pathlib.Path = DEFAULT_EVENTS_PATH,
    db_path: pathlib.Path = DEFAULT_DB_PATH,
) -> dict:
    """Emit one structured JSON event to events.jsonl and SQLite events table."""
    event = {
        "run_id": run_id,
        "step": step,
        "status": status,
        "attempt": attempt,
        "duration_ms": round(duration_ms, 2),
        "idempotency_key": idempotency_key,
        "timestamp": _utc_now(),
        "metadata": metadata or {},
    }
    with _LOCK:
        init_events_db(db_path)
        events_path = pathlib.Path(events_path)
        events_path.parent.mkdir(parents=True, exist_ok=True)
        with events_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, default=str) + "\n")

        conn = sqlite3.connect(str(db_path), check_same_thread=False)
        conn.execute(
            """INSERT INTO events
               (run_id, step, status, attempt, duration_ms, idempotency_key, timestamp, metadata)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                event["run_id"],
                event["step"],
                event["status"],
                event["attempt"],
                event["duration_ms"],
                event["idempotency_key"],
                event["timestamp"],
                json.dumps(event["metadata"], default=str),
            ),
        )
        conn.commit()
        conn.close()
    return event


def read_events(events_path: pathlib.Path = DEFAULT_EVENTS_PATH, limit: int = 500) -> list[dict]:
    if not events_path.exists():
        return []
    lines = events_path.read_text(encoding="utf-8").strip().splitlines()
    events = [json.loads(line) for line in lines if line.strip()]
    return events[-limit:]


def compute_reliability_metrics(events: list[dict]) -> list[dict]:
    """
    Compute per-step reliability metrics from structured events:
    - total_runs, success_count, dead_letter_count, success_rate_pct
    - mean_attempts, p95_duration_ms
    """
    # Group terminal outcomes per (step, run_id)
    by_step_run: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for ev in events:
        if ev["status"] in ("done", "dead_letter", "retry", "compensated"):
            by_step_run[ev["step"]][ev["run_id"]].append(ev)

    report = []
    for step, runs in sorted(by_step_run.items()):
        total = 0
        successes = 0
        dead_letters = 0
        attempts_list = []
        durations = []

        for run_id, evs in runs.items():
            terminal = [e for e in evs if e["status"] in ("done", "dead_letter")]
            if not terminal:
                continue
            last = terminal[-1]
            total += 1
            if last["status"] == "done":
                successes += 1
            elif last["status"] == "dead_letter":
                dead_letters += 1
            attempts_list.append(max(e.get("attempt", 1) for e in evs))
            durations.append(last.get("duration_ms", 0.0))

        if total == 0:
            continue

        durations_sorted = sorted(durations)
        p95_idx = min(len(durations_sorted) - 1, max(0, math.ceil(0.95 * len(durations_sorted)) - 1))
        p95_ms = durations_sorted[p95_idx]

        report.append({
            "step": step,
            "total_runs": total,
            "success_count": successes,
            "dead_letter_count": dead_letters,
            "success_rate_pct": round((successes / total) * 100.0, 2),
            "mean_attempts": round(sum(attempts_list) / len(attempts_list), 2),
            "p95_duration_ms": round(p95_ms, 2),
        })

    return report
