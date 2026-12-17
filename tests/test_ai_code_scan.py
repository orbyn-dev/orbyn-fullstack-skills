import io
import importlib.util
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCANNER_PATH = ROOT / "skills" / "orbyn-ai-application" / "scripts" / "code_scan.py"
SPEC = importlib.util.spec_from_file_location("orbyn_ai_code_scan", SCANNER_PATH)
code_scan = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = code_scan
SPEC.loader.exec_module(code_scan)


class AiCodeScanTests(unittest.TestCase):
    def test_clean_agent_code_passes_strict(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "agent.py").write_text(
                "import json\n"
                "from pydantic import BaseModel\n"
                "class Reply(BaseModel):\n"
                "    answer: str\n"
                "client = OpenAI(timeout=15)\n"
                "max_steps = 4\n"
                "while True:\n"
                "    res = client.chat.completions.create(model='m', messages=[])\n"
                "    Reply.model_validate(json.loads(res.text))\n"
                "    break\n",
                encoding="utf-8",
            )
            (root / "test_agent.py").write_text("assert True\n", encoding="utf-8")
            out = io.StringIO()
            with redirect_stdout(out):
                rc = code_scan.main([str(root), "--strict", "--json"])
            payload = json.loads(out.getvalue())
            self.assertEqual(rc, code_scan.EXIT_OK)
            self.assertEqual(payload["findings"], [])
            self.assertEqual(payload["failing"], 0)

    def test_flags_unbounded_loop_missing_timeout_unvalidated_and_shell(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "risky.py"
            path.write_text(
                "import json, os\n"
                "while True:\n"
                "    res = client.chat.completions.create(model='m', messages=[])\n"
                "    cmd = json.loads(res.text)['cmd']\n"
                "    os.system(cmd)\n",
                encoding="utf-8",
            )
            findings = code_scan.scan_file(path, path.read_text(encoding="utf-8"))
            rules = {f.rule for f in findings}
            expected = {
                "unbounded-loop", "model-call-without-timeout",
                "unvalidated-model-output", "model-output-to-shell",
            }
            self.assertTrue(expected.issubset(rules))
            out = io.StringIO()
            with redirect_stdout(out):
                rc = code_scan.main([str(path), "--strict"])
            self.assertEqual(rc, code_scan.EXIT_FINDINGS)

    def test_flags_hardcoded_credential_redacted_and_honors_fixture_marker(self):
        fake_secret = "sk-" + ("A1b2C3d4" * 4)
        with tempfile.TemporaryDirectory() as tmp:
            flagged = Path(tmp) / "leak.py"
            flagged.write_text(f"API_KEY = '{fake_secret}'\n", encoding="utf-8")
            out = io.StringIO()
            with redirect_stdout(out):
                rc = code_scan.main([str(flagged), "--json"])
            self.assertEqual(rc, code_scan.EXIT_FINDINGS)
            payload = json.loads(out.getvalue())
            self.assertEqual([f["rule"] for f in payload["findings"]], ["hardcoded-credential"])
            self.assertIn("redacted", payload["findings"][0]["message"])
            self.assertNotIn(fake_secret, out.getvalue())

            fixture = Path(tmp) / "fixture.py"
            fixture.write_text(f"API_KEY = '{fake_secret}'  # scan: fixture\n", encoding="utf-8")
            out_ok = io.StringIO()
            with redirect_stdout(out_ok):
                rc_ok = code_scan.main([str(fixture), "--json"])
            self.assertEqual(rc_ok, code_scan.EXIT_OK)
            payload_ok = json.loads(out_ok.getvalue())
            self.assertEqual([f["rule"] for f in payload_ok["findings"]], ["allowed-fixture"])
            self.assertNotIn(fake_secret, out_ok.getvalue())


if __name__ == "__main__":
    unittest.main()
