"""
test_workflow.py - Comprehensive Unit & Integration Test Suite for Topic 11.
Covers: DAG topological sorting, cycle detection, parallel execution, idempotency,
crash-resume, HITL pause/resume, Saga compensation, and reliability metrics.
"""
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from engine import Step, topological_levels, run_workflow, get_run_details
from idempotent import idempotency_key, once
from observability import compute_reliability_metrics, read_events
from steps import build_invoice_workflow

SAMPLE_INVOICE = (
    "INVOICE #INV-2026-1001\n"
    "Vendor: Acme Cloud\n"
    "Services: Managed Kubernetes Cluster & Storage\n"
    "Total Amount Due: $3,750.50"
)


class TestWorkflowEngine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_path = pathlib.Path(self.tmp.name)
        self.db_path = self.tmp_path / "test_runs.db"
        self.events_path = self.tmp_path / "test_events.jsonl"
        self.ledger_path = self.tmp_path / "test_ledger.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_01_topological_levels_and_parallelism(self):
        wf = build_invoice_workflow()
        levels = topological_levels(wf)
        level_ids = [[s.id for s in lvl] for lvl in levels]
        self.assertEqual(level_ids[0], ["ingest"])
        self.assertEqual(set(level_ids[1]), {"validate_schema", "check_vendor"})
        self.assertEqual(level_ids[2], ["classify"])
        self.assertEqual(level_ids[3], ["review"])
        self.assertEqual(level_ids[4], ["post_to_ledger"])
        self.assertEqual(level_ids[5], ["notify"])

    def test_02_cycle_detection(self):
        steps = [
            Step("a", lambda c: {}, depends_on=["b"]),
            Step("b", lambda c: {}, depends_on=["a"]),
        ]
        with self.assertRaises(ValueError):
            topological_levels(steps)

    def test_03_idempotency_key_is_deterministic(self):
        k1 = idempotency_key("post", {"a": 1, "b": 2})
        k2 = idempotency_key("post", {"b": 2, "a": 1})
        self.assertEqual(k1, k2)
        self.assertEqual(len(k1), 20)

    def test_04_hitl_pause_and_resume(self):
        ctx = {"document_text": SAMPLE_INVOICE, "_ledger_path": self.ledger_path}
        res1 = run_workflow("run-hitl-1", build_invoice_workflow(), ctx, db_path=self.db_path, events_path=self.events_path)
        self.assertEqual(res1["status"], "awaiting_approval")
        self.assertEqual(res1["paused_at"], "review")

        # Approve and resume
        ctx["approved:review"] = True
        res2 = run_workflow("run-hitl-1", build_invoice_workflow(), ctx, db_path=self.db_path, events_path=self.events_path)
        self.assertEqual(res2["status"], "completed")
        self.assertEqual(res2["ctx"]["classify"]["category"], "CLOUD_INFRASTRUCTURE")
        self.assertEqual(res2["ctx"]["classify"]["total_amount"], 3750.50)

    def test_05_double_run_idempotency(self):
        ctx = {"document_text": SAMPLE_INVOICE, "approved:review": True, "_ledger_path": self.ledger_path}
        res1 = run_workflow("run-idem-1", build_invoice_workflow(), ctx, db_path=self.db_path, events_path=self.events_path)
        self.assertEqual(res1["status"], "completed")
        ledger_after_1 = json.loads(self.ledger_path.read_text(encoding="utf-8"))
        self.assertEqual(len(ledger_after_1), 2)  # post_to_ledger + notify

        # Re-run with same run_id
        res2 = run_workflow("run-idem-1", build_invoice_workflow(), dict(ctx), db_path=self.db_path, events_path=self.events_path)
        self.assertEqual(res2["status"], "completed")
        ledger_after_2 = json.loads(self.ledger_path.read_text(encoding="utf-8"))
        self.assertEqual(len(ledger_after_2), 2)  # Strictly no duplicate side effects

        # Also test direct `once()` call with same payload
        direct = once(
            "post_to_ledger",
            {
                "run_id": "run-idem-1",
                "invoice_number": res1["ctx"]["classify"]["invoice_number"],
                "category": "CLOUD_INFRASTRUCTURE",
                "total_amount": 3750.5,
                "vendor": "acme cloud",
            },
            lambda p: {"posted": True},
            run_id="run-idem-1",
            ledger_path=self.ledger_path,
            db_path=self.db_path,
        )
        self.assertTrue(direct["skipped"])

    def test_06_saga_compensation_on_dead_letter(self):
        ctx = {
            "document_text": SAMPLE_INVOICE,
            "approved:review": True,
            "inject_notify_dead_letter": True,
            "_ledger_path": self.ledger_path,
        }
        res = run_workflow("run-saga-1", build_invoice_workflow(), ctx, db_path=self.db_path, events_path=self.events_path)
        self.assertEqual(res["status"], "compensated")
        self.assertEqual(res["failed_at"], "notify")
        self.assertEqual(len(res["compensations"]), 1)
        self.assertEqual(res["compensations"][0]["step"], "post_to_ledger")

        ledger = json.loads(self.ledger_path.read_text(encoding="utf-8"))
        entry = list(ledger.values())[0]
        self.assertTrue(entry["compensated"])
        self.assertEqual(entry["compensation_result"]["action"], "void_ledger_entry")

    def test_07_observability_metrics_computation(self):
        ctx = {"document_text": SAMPLE_INVOICE, "approved:review": True, "_ledger_path": self.ledger_path}
        run_workflow("run-obs-1", build_invoice_workflow(), ctx, db_path=self.db_path, events_path=self.events_path)
        events = read_events(self.events_path)
        metrics = compute_reliability_metrics(events)
        self.assertGreaterEqual(len(metrics), 6)
        for m in metrics:
            self.assertEqual(m["success_rate_pct"], 100.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
