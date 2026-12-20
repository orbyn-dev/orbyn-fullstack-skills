"""Exercise process contention and ownership through the public CLI."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


TOOL = Path(__file__).resolve().parents[1] / "skills/orbyn-workflow/scripts/run_claim.py"


class RunClaim(unittest.TestCase):
    def test_only_one_session_can_start_and_release(self):
        with tempfile.TemporaryDirectory() as folder:
            command = [sys.executable, str(TOOL), "--root", folder]
            inputs = Path(folder) / "inputs.json"
            keys = "revision base selection dependencies toolchain fixture platform provider policy mode"
            inputs.write_text(json.dumps(dict.fromkeys(keys.split(), "fixture")))
            acquire = command + ["acquire", str(inputs)]
            runs = [subprocess.Popen(acquire, stdout=subprocess.PIPE) for _ in range(2)]
            records = [json.loads(run.communicate(timeout=15)[0]) for run in runs]
            self.assertEqual(sorted(run.returncode for run in runs), [0, 1])
            winner, other = sorted(records, key=lambda item: item["state"])
            self.assertEqual((winner["state"], other["state"]), ("acquired", "active"))
            self.assertEqual(winner["output"], other["output"])
            self.assertNotIn("owner", other)
            release = command + ["release", winner["owner"]]
            subprocess.check_output(release)
            new = json.loads(subprocess.check_output(acquire))
            self.assertNotEqual(new["output"], winner["output"])
            self.assertTrue(Path(winner["output"]).is_dir())
            self.assertEqual(json.loads(subprocess.run(release, stdout=subprocess.PIPE).stdout)["state"],
                             "not-owner")

    def test_ambiguous_or_empty_identity_cannot_claim(self):
        with tempfile.TemporaryDirectory() as folder:
            inputs = Path(folder) / "inputs.json"
            command = [sys.executable, TOOL, "--root", folder, "acquire", inputs]
            keys = "revision base selection dependencies toolchain fixture platform provider policy mode"
            base = json.dumps(dict.fromkeys(keys.split(), "fixture"))[:-1]
            for extra in ('"base": "again"', '"extra": 1', '"extra": "  "', '"": "extra"'):
                with self.subTest(extra=extra):
                    inputs.write_text(base + ", " + extra + "}")
                    self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
            self.assertFalse(list(Path(folder).glob("run-*")))
