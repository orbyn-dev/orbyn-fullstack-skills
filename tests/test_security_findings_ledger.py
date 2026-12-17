#!/usr/bin/env python3
"""Unit tests for skills/orbyn-security-remediation/scripts/findings_ledger.py."""
from __future__ import annotations

import ast
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/orbyn-security-remediation/scripts/findings_ledger.py"
TODAY = "2026-12-17"


def verified(**overrides: object) -> dict:
    item = {
        "id": "tm:T1", "source": "audit-2026-12", "class": "CWE-863",
        "severity": "high", "status": "verified", "fix_ref": "commit:abc1234",
        "regression_test": "tests/test_authz.py::test_revoked_stream",
        "preventive_control": "eslint rule no-unchecked-stream-frame",
        "fixer": "alice", "verifier": "bob",
    }
    item.update(overrides)
    return item


class FindingsLedgerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name).resolve()
        self.repo = self.dir / "repo"
        (self.repo / "tests").mkdir(parents=True)
        (self.repo / "tests/test_authz.py").write_text("def test_revoked_stream(): pass\n")

    def run_cli(self, findings: list[dict], *extra: str) -> tuple[int, dict]:
        ledger = self.dir / "ledger.json"
        ledger.write_text(json.dumps({"findings": findings}))
        proc = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), str(ledger), "--today", TODAY, "--json", *extra],
            capture_output=True, text=True,
        )
        self.assertIn(proc.returncode, (0, 1), proc.stderr)
        return proc.returncode, json.loads(proc.stdout)

    def test_script_uses_standard_library_only(self) -> None:
        tree = ast.parse(SCRIPT.read_text())
        imports = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        imports |= {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
        self.assertTrue(imports <= set(sys.stdlib_module_names), imports - set(sys.stdlib_module_names))

    def test_valid_ledger_passes(self) -> None:
        findings = [
            verified(),
            {"id": "tm:T2", "source": "audit-2026-12", "class": "CWE-287", "severity": "high",
             "status": "open", "opened": "2026-12-10"},
            {"id": "tm:T3", "source": "audit-2026-12", "class": "CWE-200", "severity": "low",
             "status": "accepted-risk", "owner": "sec-owner",
             "reason": "Legacy export retired next quarter", "expiry": "2027-03-01"},
        ]
        code, report = self.run_cli(findings, "--root", str(self.repo), "--gate")
        self.assertEqual(code, 0)
        self.assertEqual(report["result"], "pass")
        self.assertEqual(report["problems"], [])
        self.assertEqual(report["sla_breaches"], [])

    def test_verifier_same_as_fixer_rejected(self) -> None:
        code, report = self.run_cli([verified(fixer="Alice", verifier="alice")])
        self.assertEqual(code, 1)
        self.assertTrue(any("is the fixer" in p["problem"] for p in report["problems"]), report["problems"])

    def test_leaked_secret_requires_rotation_record(self) -> None:
        findings = [
            verified(id="sec-1", **{"class": "CWE-798"}),
            verified(id="sec-2", secret_exposed=True),
        ]
        code, report = self.run_cli(findings)
        self.assertEqual(code, 1)
        by_id = {p["id"]: p["problem"] for p in report["problems"]}
        self.assertIn("rotation", by_id.get("sec-1", ""))
        self.assertIn("rotation", by_id.get("sec-2", ""))

        rotated = verified(id="sec-3", **{"class": "CWE-798"}, rotation="revoked-2026-12-16-ticket-99")
        ok_code, ok_report = self.run_cli([rotated], "--root", str(self.repo))
        self.assertEqual(ok_code, 0)
        self.assertEqual(ok_report["problems"], [])

    def test_missing_or_escaping_regression_test_path_flagged(self) -> None:
        (self.dir / "outside_test.py").write_text("def test_x(): pass\n")
        findings = [
            verified(id="tm:T4", regression_test="tests/does_not_exist.py"),
            verified(id="tm:T5", regression_test="../outside_test.py"),
        ]
        code, report = self.run_cli(findings, "--root", str(self.repo))
        self.assertEqual(code, 1)
        ids = {p["id"] for p in report["problems"] if "does not exist under" in p["problem"]}
        self.assertEqual(ids, {"tm:T4", "tm:T5"})

    def test_expired_risk_acceptance_and_sla_breach_flagged(self) -> None:
        expired = {
            "id": "tm:T6", "source": "audit-2026-12", "class": "CWE-200", "severity": "medium",
            "status": "accepted-risk", "owner": "sec-owner",
            "reason": "Deferred pending refactor", "expiry": "2026-12-01",
        }
        code, report = self.run_cli([expired])
        self.assertEqual(code, 1)
        self.assertTrue(any("expired" in p["problem"] for p in report["problems"]), report["problems"])

        overdue = {
            "id": "tm:T7", "source": "audit-2026-12", "class": "CWE-89",
            "severity": "critical", "status": "open", "opened": "2026-12-01",
        }
        non_gate_code, non_gate = self.run_cli([overdue])
        self.assertEqual(non_gate_code, 0)
        self.assertEqual(len(non_gate["sla_breaches"]), 1)
        gate_code, gated = self.run_cli([overdue], "--gate")
        self.assertEqual(gate_code, 1)
        self.assertEqual(len(gated["gate_breaches"]), 1)


if __name__ == "__main__":
    unittest.main()
