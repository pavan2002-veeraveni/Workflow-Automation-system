"""
test_auth_rbac.py - Authentication & Role-Based Access Control (RBAC) test suite.
Covers: scrypt hashing, JWT signing/tampering/expiry, self-registration defaults,
401 unauthenticated rejection, full 4-role permission matrix (403 enforcement),
server-side approver attribution, admin role management guards, and audit logs.
"""
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

import api
import auth
import engine
import idempotent
import observability


class TestAuthAndRBAC(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_path = pathlib.Path(self.tmp.name)
        self.db_path = self.tmp_path / "rbac_test.db"
        self.events_path = self.tmp_path / "events.jsonl"
        self.ledger_path = self.tmp_path / "side_effects.json"

        self._orig_engine_db = engine.DEFAULT_DB_PATH
        self._orig_obs_db = observability.DEFAULT_DB_PATH
        self._orig_obs_events = observability.DEFAULT_EVENTS_PATH
        self._orig_idem_db = idempotent.DEFAULT_DB_PATH
        self._orig_idem_ledger = idempotent.DEFAULT_LEDGER_PATH

        engine.DEFAULT_DB_PATH = self.db_path
        observability.DEFAULT_DB_PATH = self.db_path
        observability.DEFAULT_EVENTS_PATH = self.events_path
        idempotent.DEFAULT_DB_PATH = self.db_path
        idempotent.DEFAULT_LEDGER_PATH = self.ledger_path

        engine.init_db(self.db_path)
        observability.init_events_db(self.db_path)
        idempotent.init_ledger_db(self.db_path)
        auth.init_auth_db(self.db_path, seed_demo=True)
        self.client = TestClient(api.app)

    def tearDown(self):
        engine.DEFAULT_DB_PATH = self._orig_engine_db
        observability.DEFAULT_DB_PATH = self._orig_obs_db
        observability.DEFAULT_EVENTS_PATH = self._orig_obs_events
        idempotent.DEFAULT_DB_PATH = self._orig_idem_db
        idempotent.DEFAULT_LEDGER_PATH = self._orig_idem_ledger
        self.tmp.cleanup()

    def _login(self, username: str, password: str) -> dict:
        resp = self.client.post("/api/auth/login", json={"username": username, "password": password})
        self.assertEqual(resp.status_code, 200, resp.text)
        token = resp.json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    def test_01_password_hashing_and_jwt_integrity(self):
        h1 = auth.hash_password("SuperSecret123!")
        h2 = auth.hash_password("SuperSecret123!")
        self.assertNotEqual(h1, h2)  # Random per-user salt
        self.assertTrue(auth.verify_password("SuperSecret123!", h1))
        self.assertFalse(auth.verify_password("WrongPassword!", h1))

        tok = auth.create_access_token("usr-1", "alice", "viewer", db_path=self.db_path)
        decoded = auth.decode_access_token(tok, db_path=self.db_path)
        self.assertEqual(decoded["sub"], "usr-1")
        self.assertEqual(decoded["role"], "viewer")

        # Tampered token signature must be rejected
        tampered = tok[:-2] + ("AA" if tok[-2:] != "AA" else "BB")
        with self.assertRaises(ValueError):
            auth.decode_access_token(tampered, db_path=self.db_path)

        # Expired token must be rejected
        expired = auth.create_access_token("usr-1", "alice", "viewer", ttl_seconds=-1, db_path=self.db_path)
        with self.assertRaises(ValueError):
            auth.decode_access_token(expired, db_path=self.db_path)

    def test_02_unauthenticated_requests_rejected_except_health(self):
        self.assertEqual(self.client.get("/api/health").status_code, 200)
        for method, path in [
            ("GET", "/api/auth/me"),
            ("GET", "/api/auth/users"),
            ("GET", "/api/auth/audit"),
            ("GET", "/api/workflow/definition"),
            ("GET", "/api/runs"),
            ("POST", "/api/runs"),
            ("GET", "/api/ledger"),
            ("GET", "/api/observability/events"),
            ("GET", "/api/observability/metrics"),
        ]:
            resp = self.client.request(method, path)
            self.assertEqual(resp.status_code, 401, f"{method} {path} expected 401, got {resp.status_code}")

    def test_03_invalid_login_and_self_registration_defaults_to_viewer(self):
        bad = self.client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
        self.assertEqual(bad.status_code, 401)

        reg = self.client.post(
            "/api/auth/register",
            json={"username": "newbie", "password": "StrongPassword123!", "role": "admin"},
        )
        self.assertEqual(reg.status_code, 201, reg.text)
        self.assertEqual(reg.json()["user"]["role"], "viewer")  # Cannot self-escalate

        hdr = {"Authorization": f"Bearer {reg.json()['access_token']}"}
        self.assertEqual(self.client.get("/api/workflow/definition", headers=hdr).status_code, 200)
        self.assertEqual(self.client.post("/api/runs", json={}, headers=hdr).status_code, 403)
        self.assertEqual(self.client.get("/api/auth/users", headers=hdr).status_code, 403)

    def test_04_rbac_matrix_across_all_roles(self):
        viewer_hdr = self._login("viewer", "ViewerPass123!")
        operator_hdr = self._login("operator", "OperatorPass123!")
        approver_hdr = self._login("approver", "ApproverPass123!")
        admin_hdr = self._login("admin", "AdminPass123!")

        # Viewer: read OK, create/approve/chaos/admin forbidden
        self.assertEqual(self.client.get("/api/workflow/definition", headers=viewer_hdr).status_code, 200)
        self.assertEqual(self.client.post("/api/runs", json={"run_id": "v1"}, headers=viewer_hdr).status_code, 403)
        self.assertEqual(self.client.get("/api/auth/audit", headers=viewer_hdr).status_code, 403)

        # Operator: start & resume OK, auto_approve/approve/chaos/admin forbidden
        op_run = self.client.post("/api/runs", json={"run_id": "op-1"}, headers=operator_hdr)
        self.assertEqual(op_run.status_code, 200)
        self.assertEqual(op_run.json()["status"], "awaiting_approval")
        self.assertEqual(
            self.client.post("/api/runs", json={"run_id": "op-2", "auto_approve": True}, headers=operator_hdr).status_code,
            403,
        )
        self.assertEqual(
            self.client.post("/api/runs", json={"run_id": "op-3", "inject_notify_dead_letter": True}, headers=operator_hdr).status_code,
            403,
        )
        self.assertEqual(
            self.client.post("/api/runs/op-1/approve/review", json={"approved": True}, headers=operator_hdr).status_code,
            403,
        )

        # Approver: approve OK (server attributes actor username, ignoring spoofed approved_by), chaos/admin forbidden
        app_res = self.client.post(
            "/api/runs/op-1/approve/review",
            json={"approved": True, "approved_by": "spoofed_ceo"},
            headers=approver_hdr,
        )
        self.assertEqual(app_res.status_code, 200)
        self.assertEqual(app_res.json()["status"], "completed")
        self.assertEqual(app_res.json()["details"]["steps"]["review"]["output"]["approved_by"], "approver")
        self.assertEqual(
            self.client.post("/api/runs", json={"run_id": "ap-chaos", "inject_notify_dead_letter": True}, headers=approver_hdr).status_code,
            403,
        )
        self.assertEqual(self.client.get("/api/auth/users", headers=approver_hdr).status_code, 403)

        # Admin: chaos & user management & audit logs OK
        saga = self.client.post(
            "/api/runs",
            json={"run_id": "adm-saga", "auto_approve": True, "inject_notify_dead_letter": True},
            headers=admin_hdr,
        )
        self.assertEqual(saga.status_code, 200)
        self.assertEqual(saga.json()["status"], "compensated")

        users = self.client.get("/api/auth/users", headers=admin_hdr)
        self.assertEqual(users.status_code, 200)
        for u in users.json():
            self.assertNotIn("password_hash", u)

        audit = self.client.get("/api/auth/audit", headers=admin_hdr)
        self.assertEqual(audit.status_code, 200)
        denied_entries = [a for a in audit.json() if not a["allowed"]]
        self.assertGreaterEqual(len(denied_entries), 4)

    def test_05_admin_role_promotion_and_self_demotion_guard(self):
        admin_hdr = self._login("admin", "AdminPass123!")
        users = self.client.get("/api/auth/users", headers=admin_hdr).json()
        admin_id = next(u["id"] for u in users if u["username"] == "admin")
        viewer_id = next(u["id"] for u in users if u["username"] == "viewer")

        # Cannot demote last/self admin
        self.assertEqual(
            self.client.patch(f"/api/auth/users/{admin_id}/role", json={"role": "viewer"}, headers=admin_hdr).status_code,
            400,
        )

        # Promote viewer -> operator, verify new permission works immediately
        promoted = self.client.patch(
            f"/api/auth/users/{viewer_id}/role", json={"role": "operator"}, headers=admin_hdr
        )
        self.assertEqual(promoted.status_code, 200)
        self.assertEqual(promoted.json()["role"], "operator")

        viewer_hdr = self._login("viewer", "ViewerPass123!")
        self.assertEqual(self.client.post("/api/runs", json={"run_id": "v-promoted"}, headers=viewer_hdr).status_code, 200)

    def test_06_serverless_multi_instance_token_compatibility(self):
        import os

        db_b = self.tmp_path / "instance_b.db"
        auth.init_auth_db(db_b, seed_demo=True)

        # Demo user IDs must match identically across separate SQLite instances
        admin_a = auth.authenticate_user("admin", "AdminPass123!", db_path=self.db_path)
        admin_b = auth.authenticate_user("admin", "AdminPass123!", db_path=db_b)
        self.assertEqual(admin_a["id"], "usr-demo-admin")
        self.assertEqual(admin_a["id"], admin_b["id"])

        # Self-registered user token minted on Instance A resolves on Instance B under VERCEL=1
        reg_user = auth.create_user("clouduser", "StrongPass123!", role="viewer", db_path=self.db_path)
        tok = auth.create_access_token(reg_user["id"], reg_user["username"], reg_user["role"], db_path=self.db_path)
        payload = auth.decode_access_token(tok, db_path=self.db_path)

        prev_vercel = os.environ.get("VERCEL")
        os.environ["VERCEL"] = "1"
        try:
            resolved = auth.resolve_user_for_token(payload, db_path=db_b)
            self.assertIsNotNone(resolved)
            self.assertEqual(resolved["username"], "clouduser")
            self.assertEqual(resolved["role"], "viewer")
        finally:
            if prev_vercel is None:
                os.environ.pop("VERCEL", None)
            else:
                os.environ["VERCEL"] = prev_vercel


if __name__ == "__main__":
    unittest.main(verbosity=2)
