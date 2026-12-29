"""Exercise the offline decision scorer through its public CLI."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "skills/orbyn-skill-creator/scripts/score_decisions.py"


class DecisionReplay(unittest.TestCase):
    def compare(self, key, predictions):
        with tempfile.TemporaryDirectory() as directory:
            for name, content in (("key", key), ("predictions", predictions)):
                (Path(directory) / name).write_text(content, encoding="utf-8")
            return subprocess.run([sys.executable, SCRIPT, "key", "predictions"],
                                  cwd=directory, capture_output=True, text=True)

    def test_ids_and_abstentions_count_in_full_denominator(self):
        result = self.compare("a,build\nb,reject\nc,defer", "c,abstain\nb,build\na,build")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {
            "total": 3, "matched": 1, "agreement": 1 / 3,
            "mismatches": ["b"], "abstentions": ["c"]})

    def test_invalid_comparisons_never_emit_scores(self):
        for invalid in ("", "a,build", "a,build\nb,reject\nb,build",
                        "a,build\nx,reject", "a,build\nb,unknown"):
            with self.subTest(invalid=invalid):
                result = self.compare("a,build\nb,reject", invalid)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
