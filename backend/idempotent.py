"""
idempotent.py - Deterministic Idempotency & Side-Effect Ledger (SQLite + JSON).
Keys are derived strictly from (step_name, canonical_json(payload)) — NEVER timestamps.
"""
import hashlib
import json
import os
import pathlib
import sqlite3
import threading
from datetime import datetime, timezone
from typing import Any, Callable, Optional

_LOCK = threading.Lock()
_BACKEND_DIR = pathlib.Path(__file__).resolve().parent
_DEFAULT_LOCAL_LEDGER = pathlib.Path("/tmp/side_effects.json") if os.getenv("VERCEL") else (_BACKEND_DIR.parent / "side_effects.json")
_DEFAULT_LOCAL_DB = pathlib.Path("/tmp/runs.db") if os.getenv("VERCEL") else (_BACKEND_DIR / "runs.db")
DEFAULT_LEDGER_PATH = pathlib.Path(os.getenv("WORKFLOW_LEDGER_PATH", str(_DEFAULT_LOCAL_LEDGER)))
DEFAULT_DB_PATH = pathlib.Path(os.getenv("WORKFLOW_DB_PATH", str(_DEFAULT_LOCAL_DB)))


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_ledger_db(db_path: pathlib.Path = DEFAULT_DB_PATH) -> None:
    db_path = pathlib.Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS side_effects (
            idempotency_key TEXT PRIMARY KEY,
            run_id TEXT,
            step TEXT,
            result TEXT,
            compensated INTEGER DEFAULT 0,
            compensation_result TEXT,
            created_at TEXT
        )
    """)
    conn.commit()
    conn.close()


def _read_json_ledger(ledger_path: pathlib.Path = DEFAULT_LEDGER_PATH) -> dict:
    if ledger_path.exists():
        try:
            return json.loads(ledger_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
    return {}


def _write_json_ledger(data: dict, ledger_path: pathlib.Path = DEFAULT_LEDGER_PATH) -> None:
    ledger_path = pathlib.Path(ledger_path)
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = ledger_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True, default=str), encoding="utf-8")
    tmp.replace(ledger_path)


def idempotency_key(step: str, payload: dict) -> str:
    """Compute a deterministic 20-char SHA-256 hex key from step name and canonical payload."""
    blob = step + ":" + json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:20]


def once(
    step: str,
    payload: dict,
    effect: Callable[[dict], Any],
    run_id: str = "unknown",
    ledger_path: pathlib.Path = DEFAULT_LEDGER_PATH,
    db_path: pathlib.Path = DEFAULT_DB_PATH,
) -> dict:
    """
    Execute `effect(payload)` at most once for a given (step, payload).
    Persists to both SQLite (`side_effects` table) and `side_effects.json`.
    """
    key = idempotency_key(step, payload)
    with _LOCK:
        init_ledger_db(db_path)
        ledger = _read_json_ledger(ledger_path)
        if key in ledger and not ledger[key].get("compensated", False):
            return {
                "skipped": True,
                "key": key,
                "previous": ledger[key]["result"],
            }

        result = effect(payload)
        record = {
            "idempotency_key": key,
            "run_id": run_id,
            "step": step,
            "result": result,
            "compensated": False,
            "compensation_result": None,
            "created_at": _utc_now(),
        }
        ledger[key] = record
        _write_json_ledger(ledger, ledger_path)

        conn = sqlite3.connect(str(db_path), check_same_thread=False)
        conn.execute(
            """INSERT OR REPLACE INTO side_effects
               (idempotency_key, run_id, step, result, compensated, compensation_result, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (key, run_id, step, json.dumps(result, default=str), 0, None, record["created_at"]),
        )
        conn.commit()
        conn.close()

        return {
            "skipped": False,
            "key": key,
            "result": result,
        }


def mark_compensated(
    key: str,
    compensation_result: Any,
    ledger_path: pathlib.Path = DEFAULT_LEDGER_PATH,
    db_path: pathlib.Path = DEFAULT_DB_PATH,
) -> dict:
    """Mark a previously recorded side effect as compensated (Saga rollback)."""
    with _LOCK:
        init_ledger_db(db_path)
        ledger = _read_json_ledger(ledger_path)
        if key in ledger:
            ledger[key]["compensated"] = True
            ledger[key]["compensation_result"] = compensation_result
            _write_json_ledger(ledger, ledger_path)

        conn = sqlite3.connect(str(db_path), check_same_thread=False)
        conn.execute(
            """UPDATE side_effects
               SET compensated = 1, compensation_result = ?
               WHERE idempotency_key = ?""",
            (json.dumps(compensation_result, default=str), key),
        )
        conn.commit()
        conn.close()
        return {"compensated": True, "key": key, "compensation_result": compensation_result}


def get_all_side_effects(db_path: pathlib.Path = DEFAULT_DB_PATH) -> list[dict]:
    init_ledger_db(db_path)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM side_effects ORDER BY created_at DESC").fetchall()
    conn.close()
    out = []
    for r in rows:
        d = dict(r)
        d["result"] = json.loads(d["result"]) if d["result"] else None
        d["compensation_result"] = json.loads(d["compensation_result"]) if d["compensation_result"] else None
        d["compensated"] = bool(d["compensated"])
        out.append(d)
    return out
