"""Only complete, matching evidence can suppress duplicate optional work."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


TOOL = Path(__file__).resolve().parents[1] / "skills/orbyn-workflow/scripts/proof_reuse.py"


class ProofReuse(unittest.TestCase):
    def test_cli_rejects_drift_incomplete_results_and_required_gates(self):
        with tempfile.TemporaryDirectory() as folder:
            expected = Path(folder) / "expected.json"
            record = Path(folder) / "record.json"
            keys = "revision base selection dependencies toolchain fixture platform provider policy mode"
            inputs = dict.fromkeys(keys.split(), "original")
            expected.write_text(json.dumps(inputs))
            good = dict(inputs=inputs, status="passed", complete=True, selected=2,
                        passed=2, skipped=0, failed=0)

            def exit_code(result, *args):
                record.write_text(json.dumps(result))
                return subprocess.run([sys.executable, TOOL, expected, record, *args],
                                      capture_output=True).returncode

            self.assertEqual(exit_code(good), 0)
            self.assertNotEqual(exit_code(good, "--required"), 0)
            for key in inputs:
                with self.subTest(field=key):
                    changed = dict(inputs, **{key: "different"})
                    self.assertNotEqual(exit_code(dict(good, inputs=changed)), 0)
            for patch in (dict(complete=False), dict(status="failed"), dict(skipped=1),
                          dict(passed=1), dict(selected=0, passed=0), dict(inputs={})):
                with self.subTest(patch=patch):
                    self.assertNotEqual(exit_code(dict(good, **patch)), 0)
