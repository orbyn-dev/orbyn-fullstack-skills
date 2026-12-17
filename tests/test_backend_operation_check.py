"""CLI tests for skills/orbyn-backend-design/scripts/operation_check.py."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/orbyn-backend-design/scripts/operation_check.py"


def valid_create_op() -> dict:
    return {
        "id": "create-invoice",
        "method": "POST",
        "path": "/accounts/{account_id}/invoices",
        "auth": "bearer token with scope invoices:write",
        "object_authz": "caller has billing-admin role on account_id",
        "validation": "CreateInvoiceBody",
        "unknown_fields": "reject",
        "idempotency": {
            "mechanism": "Idempotency-Key header stored with body hash",
            "scope": "per account and caller",
            "retention": "24h",
            "on_mismatch": "422 idempotency_key_reused",
        },
        "concurrency": "unique constraint on (account_id, external_ref)",
        "deadline_ms": 3000,
        "downstream": [
            {"name": "tax-quote", "timeout_ms": 800, "retries": 1, "backoff": "exponential with jitter", "idempotent": True}
        ],
        "publishes": [{"topic": "invoice.created", "delivery": "outbox"}],
        "errors": [
            {"code": "validation_failed", "status": 422, "retryable": False},
            {"code": "account_not_found", "status": 404, "retryable": False},
            {"code": "duplicate_external_ref", "status": 409, "retryable": False},
            {"code": "tax_unavailable", "status": 503, "retryable": True},
        ],
    }


class BackendOperationCheckTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def run_json_spec(self, operations: list[dict], *extra: str) -> tuple[int, dict]:
        spec = self.dir / "operations.json"
        spec.write_text(json.dumps({"operations": operations}), encoding="utf-8")
        proc = subprocess.run([sys.executable, str(SCRIPT), str(spec), "--json", *extra], capture_output=True, text=True)
        return proc.returncode, json.loads(proc.stdout)

    def test_valid_json_spec_passes_strict(self) -> None:
        code, report = self.run_json_spec([valid_create_op()], "--strict")
        self.assertEqual(code, 0)
        self.assertTrue(report["ok"])
        self.assertEqual((report["errors"], report["warnings"]), (0, 0))

    def test_valid_markdown_table_passes_strict(self) -> None:
        md = self.dir / "design.md"
        md.write_text(
            "| id | method | path | auth | object authz | validation | unknown fields | idempotency | concurrency | errors | publishes |\n"
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |\n"
            "| send | POST | /invoices/{id}/send | bearer, invoices:write | caller is billing-admin on invoice account | SendBody | reject | Idempotency-Key header | conditional update WHERE status = 'draft' | validation_failed 422, not_found 404, not_draft 409 | invoice.sent delivery=outbox |\n",
            encoding="utf-8",
        )
        proc = subprocess.run([sys.executable, str(SCRIPT), str(md), "--strict", "--json"], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue(json.loads(proc.stdout)["ok"])

    def test_missing_idempotency_on_post_fails(self) -> None:
        op = valid_create_op()
        op.pop("idempotency")
        code, report = self.run_json_spec([op])
        self.assertEqual(code, 1)
        self.assertTrue(any("not idempotent" in f["message"] for f in report["findings"] if f["severity"] == "error"))

    def test_vague_concurrency_in_a_transaction_fails(self) -> None:
        op = valid_create_op()
        op["concurrency"] = "in a transaction"
        code, report = self.run_json_spec([op])
        self.assertEqual(code, 1)
        self.assertTrue(any("names no mechanism" in f["message"] for f in report["findings"] if f["severity"] == "error"))

    def test_vague_object_authz_fails(self) -> None:
        op = valid_create_op()
        op["object_authz"] = "authenticated user"
        code, report = self.run_json_spec([op])
        self.assertEqual(code, 1)
        self.assertTrue(any("only restates authentication" in f["message"] for f in report["findings"] if f["severity"] == "error"))

    def test_retryable_4xx_fails(self) -> None:
        op = valid_create_op()
        op["errors"][0] = {"code": "validation_failed", "status": 422, "retryable": True}
        code, report = self.run_json_spec([op])
        self.assertEqual(code, 1)
        self.assertTrue(any("marked retryable" in f["message"] for f in report["findings"] if f["severity"] == "error"))

    def test_retry_budget_exceeding_deadline_fails(self) -> None:
        op = valid_create_op()
        op["deadline_ms"] = 2000
        op["downstream"][0]["timeout_ms"] = 800
        op["downstream"][0]["retries"] = 2
        code, report = self.run_json_spec([op])
        self.assertEqual(code, 1)
        self.assertTrue(any("above the 2000 ms deadline" in f["message"] for f in report["findings"] if f["severity"] == "error"))

    def test_mass_assignment_and_missing_outbox_fail(self) -> None:
        op = valid_create_op()
        op["unknown_fields"] = "allow"
        op["publishes"] = [{"topic": "invoice.created", "delivery": "direct broker call"}]
        code, report = self.run_json_spec([op])
        self.assertEqual(code, 1)
        msgs = [f["message"] for f in report["findings"] if f["severity"] == "error"]
        self.assertTrue(any("mass assignment" in m for m in msgs))
        self.assertTrue(any("outbox" in m for m in msgs))

    def test_unreadable_input_returns_exit_code_2(self) -> None:
        proc = subprocess.run([sys.executable, str(SCRIPT), str(self.dir / "missing.json")], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)


if __name__ == "__main__":
    unittest.main()
