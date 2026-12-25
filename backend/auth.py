"""
auth.py - Authentication & Role-Based Access Control (RBAC) module.
Uses Python standard library crypto only (zero extra external dependencies):
- Password hashing: scrypt with random per-user 16-byte salt + hmac.compare_digest
- Tokens: RFC 7519 HS256 JWT signed with HMAC-SHA256
- Persistence: SQLite `users` and `audit_logs` tables alongside workflow state
"""
import base64
import hashlib
import hmac
import json
import os
import pathlib
import secrets
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from engine import DEFAULT_DB_PATH

_AUTH_LOCK = threading.Lock()
TOKEN_TTL_SECONDS = int(os.getenv("AUTH_TOKEN_TTL_SECONDS", "28800"))  # 8 hours

VALID_ROLES = ("viewer", "operator", "approver", "admin")

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "viewer": {
        "workflow:read",
        "runs:read",
        "ledger:read",
        "observability:read",
    },
    "operator": {
        "workflow:read",
        "runs:read",
        "runs:create",
        "runs:resume",
        "ledger:read",
        "observability:read",
    },
    "approver": {
        "workflow:read",
        "runs:read",
        "runs:create",
        "runs:resume",
        "runs:approve",
        "runs:auto_approve",
        "ledger:read",
        "observability:read",
    },
    "admin": {
        "workflow:read",
        "runs:read",
        "runs:create",
        "runs:resume",
        "runs:approve",
        "runs:auto_approve",
        "runs:chaos",
        "ledger:read",
        "observability:read",
        "users:manage",
        "audit:read",
    },
}

# Local/demo seed accounts with deterministic IDs so every serverless instance matches
# (disable in strict production via AUTH_SEED_DEMO_USERS=false)
_DEMO_SEED_ACCOUNTS = [
    ("usr-demo-admin", "admin", "AdminPass123!", "admin"),
    ("usr-demo-approver", "approver", "ApproverPass123!", "approver"),
    ("usr-demo-operator", "operator", "OperatorPass123!", "operator"),
    ("usr-demo-viewer", "viewer", "ViewerPass123!", "viewer"),
]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def get_secret_key(db_path: pathlib.Path = DEFAULT_DB_PATH) -> bytes:
    """Resolve JWT signing key from AUTH_SECRET_KEY or persisted data-dir secret file."""
    env_key = os.getenv("AUTH_SECRET_KEY")
    if env_key:
        return env_key.encode("utf-8")
    db_path = pathlib.Path(db_path)
    secret_file = db_path.parent / ".auth_secret"
    with _AUTH_LOCK:
        if secret_file.exists():
            return secret_file.read_text(encoding="utf-8").strip().encode("utf-8")
        db_path.parent.mkdir(parents=True, exist_ok=True)
        generated = secrets.token_hex(32)
        secret_file.write_text(generated, encoding="utf-8")
        try:
            os.chmod(secret_file, 0o600)
        except OSError:
            pass
        return generated.encode("utf-8")


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${_b64url_encode(salt)}${_b64url_encode(derived)}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, salt_b64, hash_b64 = stored_hash.split("$", 2)
        if scheme != "scrypt":
            return False
        salt = _b64url_decode(salt_b64)
        expected = _b64url_decode(hash_b64)
        actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=len(expected))
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def create_access_token(
    user_id: str,
    username: str,
    role: str,
    ttl_seconds: int = TOKEN_TTL_SECONDS,
    db_path: pathlib.Path = DEFAULT_DB_PATH,
) -> str:
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": user_id,
        "username": username,
        "role": role,
        "iat": now,
        "exp": now + ttl_seconds,
    }
    signing_input = (
        f"{_b64url_encode(json.dumps(header, separators=(',', ':')).encode('utf-8'))}."
        f"{_b64url_encode(json.dumps(payload, separators=(',', ':')).encode('utf-8'))}"
    )
    sig = hmac.new(get_secret_key(db_path), signing_input.encode("ascii"), hashlib.sha256).digest()
    return f"{signing_input}.{_b64url_encode(sig)}"


def decode_access_token(token: str, db_path: pathlib.Path = DEFAULT_DB_PATH) -> dict[str, Any]:
    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("Malformed JWT token")
    header_b64, payload_b64, sig_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}"
    expected_sig = hmac.new(get_secret_key(db_path), signing_input.encode("ascii"), hashlib.sha256).digest()
    actual_sig = _b64url_decode(sig_b64)
    if not hmac.compare_digest(actual_sig, expected_sig):
        raise ValueError("Invalid token signature")
    header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
    if header.get("alg") != "HS256":
        raise ValueError("Unsupported token algorithm")
    payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    if int(payload.get("exp", 0)) < int(time.time()):
        raise ValueError("Token has expired")
    return payload


def get_permissions(role: str) -> list[str]:
    return sorted(ROLE_PERMISSIONS.get(role, set()))


def has_permission(role: str, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, set())


def _serialize_user(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "username": row["username"],
        "role": row["role"],
        "is_active": bool(row["is_active"]),
        "permissions": get_permissions(row["role"]),
        "created_at": row["created_at"],
    }


def init_auth_db(db_path: pathlib.Path = DEFAULT_DB_PATH, seed_demo: Optional[bool] = None) -> None:
    db_path = pathlib.Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if seed_demo is None:
        seed_demo = os.getenv("AUTH_SEED_DEMO_USERS", "true").lower() in ("1", "true", "yes")

    with _AUTH_LOCK:
        conn = sqlite3.connect(str(db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT,
                role TEXT,
                action TEXT NOT NULL,
                resource TEXT NOT NULL,
                allowed INTEGER NOT NULL,
                detail TEXT,
                timestamp TEXT NOT NULL
            )
        """)
        conn.commit()

        if seed_demo:
            for uid, uname, pwd, role in _DEMO_SEED_ACCOUNTS:
                existing = conn.execute("SELECT id FROM users WHERE username=?", (uname,)).fetchone()
                if not existing:
                    conn.execute(
                        "INSERT INTO users (id, username, password_hash, role, is_active, created_at) VALUES (?, ?, ?, ?, 1, ?)",
                        (uid, uname, hash_password(pwd), role, _utc_now()),
                    )
            conn.commit()
        conn.close()


def create_user(
    username: str,
    password: str,
    role: str = "viewer",
    db_path: pathlib.Path = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    username = username.strip().lower()
    if len(username) < 3 or len(username) > 40:
        raise ValueError("Username must be between 3 and 40 characters")
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters")
    if role not in VALID_ROLES:
        raise ValueError(f"Invalid role '{role}'. Must be one of: {', '.join(VALID_ROLES)}")

    init_auth_db(db_path)
    user_id = f"usr-{uuid.uuid4().hex[:8]}"
    now = _utc_now()
    with _AUTH_LOCK:
        conn = sqlite3.connect(str(db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute(
                "INSERT INTO users (id, username, password_hash, role, is_active, created_at) VALUES (?, ?, ?, ?, 1, ?)",
                (user_id, username, hash_password(password), role, now),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
            return _serialize_user(row)
        except sqlite3.IntegrityError:
            raise ValueError(f"Username '{username}' is already taken")
        finally:
            conn.close()


def authenticate_user(
    username: str,
    password: str,
    db_path: pathlib.Path = DEFAULT_DB_PATH,
) -> Optional[dict[str, Any]]:
    init_auth_db(db_path)
    uname = username.strip().lower()
    with _AUTH_LOCK:
        conn = sqlite3.connect(str(db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM users WHERE username=?", (uname,)).fetchone()
        conn.close()
    if not row or not row["is_active"]:
        return None
    if not verify_password(password, row["password_hash"]):
        return None
    return _serialize_user(row)


def get_user_by_id(user_id: str, db_path: pathlib.Path = DEFAULT_DB_PATH) -> Optional[dict[str, Any]]:
    init_auth_db(db_path)
    with _AUTH_LOCK:
        conn = sqlite3.connect(str(db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        conn.close()
    if not row or not row["is_active"]:
        return None
    return _serialize_user(row)


def get_user_by_username(username: str, db_path: pathlib.Path = DEFAULT_DB_PATH) -> Optional[dict[str, Any]]:
    init_auth_db(db_path)
    with _AUTH_LOCK:
        conn = sqlite3.connect(str(db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM users WHERE username=?", (username.strip().lower(),)).fetchone()
        conn.close()
    if not row:
        return None
    return _serialize_user(row)


def resolve_user_for_token(payload: dict[str, Any], db_path: pathlib.Path = DEFAULT_DB_PATH) -> Optional[dict[str, Any]]:
    """
    Resolve an authenticated user from a verified JWT payload.
    - Checks SQLite by `sub` first (enforces active flag and live role updates).
    - On ephemeral serverless filesystems (VERCEL=1), if a cold instance's `/tmp` DB
      does not yet contain a user created on another instance, falls back to username
      lookup or the cryptographically verified JWT claims (unless explicitly deactivated).
    """
    sub = payload.get("sub", "")
    username = str(payload.get("username", "")).strip().lower()
    role = str(payload.get("role", ""))

    init_auth_db(db_path)
    with _AUTH_LOCK:
        conn = sqlite3.connect(str(db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM users WHERE id=?", (sub,)).fetchone()
        if row:
            conn.close()
            return _serialize_user(row) if row["is_active"] else None
        if os.getenv("VERCEL") and username:
            by_name = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
            conn.close()
            if by_name:
                return _serialize_user(by_name) if by_name["is_active"] else None
            if role in VALID_ROLES:
                return {
                    "id": sub,
                    "username": username,
                    "role": role,
                    "is_active": True,
                    "permissions": get_permissions(role),
                    "created_at": _utc_now(),
                }
            return None
        conn.close()
    return None


def list_users(db_path: pathlib.Path = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    init_auth_db(db_path)
    with _AUTH_LOCK:
        conn = sqlite3.connect(str(db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM users ORDER BY created_at ASC").fetchall()
        conn.close()
    return [_serialize_user(r) for r in rows]


def update_user_role(
    user_id: str,
    new_role: str,
    actor_user_id: str,
    db_path: pathlib.Path = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    if new_role not in VALID_ROLES:
        raise ValueError(f"Invalid role '{new_role}'. Must be one of: {', '.join(VALID_ROLES)}")
    init_auth_db(db_path)
    with _AUTH_LOCK:
        conn = sqlite3.connect(str(db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        target = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        if not target:
            conn.close()
            raise KeyError("User not found")
        if target["role"] == "admin" and new_role != "admin":
            admin_count = conn.execute(
                "SELECT COUNT(*) FROM users WHERE role='admin' AND is_active=1"
            ).fetchone()[0]
            if admin_count <= 1:
                conn.close()
                raise ValueError("Cannot demote the last active admin")
            if user_id == actor_user_id:
                conn.close()
                raise ValueError("Admins cannot demote themselves")
        conn.execute("UPDATE users SET role=? WHERE id=?", (new_role, user_id))
        conn.commit()
        updated = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        conn.close()
    return _serialize_user(updated)


def record_audit(
    action: str,
    resource: str,
    allowed: bool,
    username: Optional[str] = None,
    role: Optional[str] = None,
    detail: str = "",
    db_path: pathlib.Path = DEFAULT_DB_PATH,
) -> None:
    init_auth_db(db_path)
    with _AUTH_LOCK:
        conn = sqlite3.connect(str(db_path), check_same_thread=False)
        conn.execute(
            "INSERT INTO audit_logs (username, role, action, resource, allowed, detail, timestamp) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (username, role, action, resource, 1 if allowed else 0, detail, _utc_now()),
        )
        conn.commit()
        conn.close()


def list_audit_logs(limit: int = 100, db_path: pathlib.Path = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    init_auth_db(db_path)
    with _AUTH_LOCK:
        conn = sqlite3.connect(str(db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        conn.close()
    return [
        {
            "id": r["id"],
            "username": r["username"],
            "role": r["role"],
            "action": r["action"],
            "resource": r["resource"],
            "allowed": bool(r["allowed"]),
            "detail": r["detail"],
            "timestamp": r["timestamp"],
        }
        for r in rows
    ]
