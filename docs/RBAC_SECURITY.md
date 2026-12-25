# Role-Based Access Control (RBAC) & Security Guide

The application enforces server-side **authentication** and **role-based authorization (RBAC)** using Python standard-library cryptography (zero extra C-extension dependencies).

## Security Design

- **Password Hashing:** `hashlib.scrypt` (`n=2^14, r=8, p=1, dklen=32`) with a unique random 16-byte salt per user (`scrypt$<salt_b64>$<hash_b64>`). Verified with constant-time `hmac.compare_digest`.
- **Token Format:** Signed RFC 7519 **HS256 JWT** (`sub`, `username`, `role`, `iat`, `exp`) using `HMAC-SHA256`. Default TTL: `8` hours (`AUTH_TOKEN_TTL_SECONDS`).
- **Signing Secret:** Read from `AUTH_SECRET_KEY` env var if set; otherwise auto-generated (`secrets.token_hex(32)`) and persisted to `<data_dir>/.auth_secret` with `0o600` permissions (gitignored). No hardcoded signing secrets in source code.
- **Least-Privilege Self-Registration:** `POST /api/auth/register` always assigns the **`viewer`** role (ignoring any client-supplied role field) to prevent self-privilege escalation.
- **Anti-Spoofing Approval Attribution:** `POST /api/runs/{run_id}/approve/{step_id}` ignores client-supplied `approved_by` and records the authenticated actor's `username`.
- **Admin Safety Guards:** Admins cannot demote themselves or the last active admin account.
- **Audit Trail:** Every login, failed login, registration, run trigger, HITL approval/rejection, role change, and **`403 Forbidden`** denial is recorded in SQLite table `audit_logs`.

## Role & Permission Matrix

| Permission / Endpoint | `viewer` | `operator` | `approver` | `admin` |
| :--- | :---: | :---: | :---: | :---: |
| `workflow:read` (`GET /api/workflow/definition`) | ✅ | ✅ | ✅ | ✅ |
| `runs:read` (`GET /api/runs`, `/api/runs/{id}`) | ✅ | ✅ | ✅ | ✅ |
| `ledger:read` (`GET /api/ledger`) | ✅ | ✅ | ✅ | ✅ |
| `observability:read` (`GET /api/observability/*`) | ✅ | ✅ | ✅ | ✅ |
| `runs:create` (`POST /api/runs`) | ❌ | ✅ | ✅ | ✅ |
| `runs:resume` (`POST /api/runs/{id}/resume`) | ❌ | ✅ | ✅ | ✅ |
| `runs:approve` (`POST /api/runs/{id}/approve/{step}`) | ❌ | ❌ | ✅ | ✅ |
| `runs:auto_approve` (`POST /api/runs` with `auto_approve: true`) | ❌ | ❌ | ✅ | ✅ |
| `runs:chaos` (`POST /api/runs` with `inject_notify_dead_letter: true`) | ❌ | ❌ | ❌ | ✅ |
| `users:manage` (`GET /api/auth/users`, `PATCH /api/auth/users/{id}/role`) | ❌ | ❌ | ❌ | ✅ |
| `audit:read` (`GET /api/auth/audit`) | ❌ | ❌ | ❌ | ✅ |

`GET /api/health` remains public for Docker Compose and CI/CD healthchecks.

## Demo Seed Accounts (Local / Evaluation)

Seeded automatically on startup when `AUTH_SEED_DEMO_USERS=true` (set `AUTH_SEED_DEMO_USERS=false` in strict production):

| Username | Password | Role |
| :--- | :--- | :--- |
| `admin` | `AdminPass123!` | `admin` |
| `approver` | `ApproverPass123!` | `approver` |
| `operator` | `OperatorPass123!` | `operator` |
| `viewer` | `ViewerPass123!` | `viewer` |

## Environment Variables

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `AUTH_SECRET_KEY` | Auto-generated in `<data_dir>/.auth_secret` | HMAC-SHA256 JWT signing key |
| `AUTH_TOKEN_TTL_SECONDS` | `28800` (8 hours) | Access token expiration lifetime |
| `AUTH_SEED_DEMO_USERS` | `true` | Seed the 4 demo accounts on empty DB |

## Verification
Automated test suite: [`backend/tests/test_auth_rbac.py`](../backend/tests/test_auth_rbac.py) (`5` tests covering hashing, JWT integrity/expiry/tampering, `401` unauthenticated blocking, registration least-privilege, full 4-role `403` matrix, approver attribution, role promotion, and self-demotion guard).
