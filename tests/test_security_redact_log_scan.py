"""Black-box CLI tests for orbyn-security-audit scripts/redact.py and scripts/log_scan.py."""
import base64
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.parse

ROOT = Path(__file__).resolve().parents[1]
REDACT = ROOT / "skills/orbyn-security-audit/scripts/redact.py"
LOG_SCAN = ROOT / "skills/orbyn-security-audit/scripts/log_scan.py"


def run_cli(script: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(script), *args], capture_output=True, text=True)


class RedactTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def test_self_test_passes(self):
        res = run_cli(REDACT, "--self-test")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("self-test ok", res.stdout)

    def test_text_json_and_har_redaction_with_scrub_and_canary_check(self):
        auth_canary = "CANARY-AUTH/91"
        cookie_canary = "CANARY-COOKIE-42"
        lit_canary = "CUSTOM-LITERAL-88"
        resp_canary = "CANARY-RESP-77"
        jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ1c2VyIn0.sig_CANARY"

        txt_in, txt_out = self.dir / "in.txt", self.dir / "out.txt"
        txt_in.write_text(
            f"Authorization: Bearer {auth_canary}\nCookie: sid={cookie_canary}\n"
            f"note: {lit_canary} jwt={jwt}\n",
            encoding="utf-8",
        )
        res = run_cli(REDACT, str(txt_in), str(txt_out), "--scrub", lit_canary,
                      "--check", auth_canary, cookie_canary, lit_canary)
        self.assertEqual(res.returncode, 0, res.stderr)
        redacted_txt = txt_out.read_text(encoding="utf-8")
        self.assertIn("[REDACTED:scrub]", redacted_txt)
        self.assertIn("[REDACTED:jwt]", redacted_txt)

        js_in, js_out = self.dir / "in.json", self.dir / "out.json"
        js_in.write_text(json.dumps({"service": "billing", "api_key": resp_canary, "nested": {"password": "pw"}}),
                         encoding="utf-8")
        res = run_cli(REDACT, str(js_in), str(js_out), "--check", resp_canary)
        self.assertEqual(res.returncode, 0, res.stderr)
        parsed = json.loads(js_out.read_text(encoding="utf-8"))
        self.assertEqual(parsed["service"], "billing")
        self.assertTrue(parsed["api_key"].startswith("[REDACTED:"))
        self.assertTrue(parsed["nested"]["password"].startswith("[REDACTED:"))

        har = {"log": {"version": "1.2", "entries": [{
            "request": {
                "url": f"https://example.test/v1?access_token={auth_canary}&page=2",
                "headers": [{"name": "Authorization", "value": f"Bearer {auth_canary}"},
                            {"name": "Accept", "value": "application/json"}],
                "cookies": [{"name": "sid", "value": cookie_canary}],
                "queryString": [{"name": "access_token", "value": auth_canary}],
                "postData": {"mimeType": "application/json", "text": json.dumps({"secret": lit_canary})},
            },
            "response": {
                "headers": [{"name": "Set-Cookie", "value": f"sid={cookie_canary}; HttpOnly"}],
                "content": {"mimeType": "application/json", "encoding": "base64",
                            "text": base64.b64encode(json.dumps({"token": resp_canary}).encode()).decode()},
            },
        }]}}
        har_in, har_out = self.dir / "in.har", self.dir / "out.har"
        har_in.write_text(json.dumps(har), encoding="utf-8")
        res = run_cli(REDACT, str(har_in), str(har_out), "--check", auth_canary, cookie_canary, lit_canary, resp_canary)
        self.assertEqual(res.returncode, 0, res.stderr)
        har_text = har_out.read_text(encoding="utf-8")
        self.assertIn("application/json", har_text)
        self.assertNotIn(resp_canary, har_text)

    def test_canary_fails_for_raw_url_encoded_and_base64_forms(self):
        canary = "CANARY+TOKEN/99"
        variants = [
            canary,
            urllib.parse.quote(canary, safe=""),
            base64.b64encode(canary.encode("utf-8")).decode("ascii"),
        ]
        for idx, payload in enumerate(variants):
            probe = self.dir / f"leak_{idx}.txt"
            probe.write_text(f"payload={payload}\n", encoding="utf-8")
            res = run_cli(REDACT, str(probe), "--check-only", "--check", canary)
            self.assertEqual(res.returncode, 1, f"expected canary failure for variant {idx}")

    def test_refuses_in_place_and_binary(self):
        src = self.dir / "same.txt"
        src.write_text("hello\n", encoding="utf-8")
        self.assertEqual(run_cli(REDACT, str(src), str(src)).returncode, 2)
        binary = self.dir / "trace.bin"
        binary.write_bytes(b"\xff\xfe\x00\x01")
        self.assertEqual(run_cli(REDACT, str(binary), str(self.dir / "out.bin")).returncode, 2)


class LogScanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def test_flags_sensitive_and_whole_object_ignores_safe_and_masks_literals(self):
        secret_key = "AKIA" + "0123456789ABCDEF"
        py_file = self.dir / "service.py"
        py_file.write_text(
            'logger.info("password reset email sent")\n'
            'logger.debug("count=%s", tokenizer_count)\n'
            'logger.info(f"login {user_password}")\n'
            f'logger.error("token=%s", auth_token, key="{secret_key}")\n'
            'logger.debug(request.body)\n',
            encoding="utf-8",
        )
        js_file = self.dir / "handler.ts"
        js_file.write_text(
            'logger.info("ok");\n'
            'logger.debug(req.headers);\n',
            encoding="utf-8",
        )
        res = run_cli(LOG_SCAN, str(self.dir), "--json")
        self.assertEqual(res.returncode, 1, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data["scanned_files"], 2)
        by_key = {(f["path"], f["line"], f["rule"]): f for f in data["findings"]}
        self.assertNotIn(("service.py", 1, "SENSITIVE_IN_LOG"), by_key)
        self.assertNotIn(("service.py", 2, "SENSITIVE_IN_LOG"), by_key)
        self.assertIn(("service.py", 3, "SENSITIVE_IN_LOG"), by_key)
        self.assertIn(("service.py", 4, "SENSITIVE_IN_LOG"), by_key)
        self.assertIn(("service.py", 5, "WHOLE_OBJECT"), by_key)
        self.assertIn(("handler.ts", 2, "WHOLE_OBJECT"), by_key)
        snippet = by_key[("service.py", 4, "SENSITIVE_IN_LOG")]["snippet"]
        self.assertNotIn(secret_key, snippet)
        self.assertIn("***MASKED***", snippet)

    def test_clean_code_and_missing_path_exit_codes(self):
        clean = self.dir / "clean.py"
        clean.write_text('logger.info("password reset email sent", request_id)\n', encoding="utf-8")
        res = run_cli(LOG_SCAN, str(clean))
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(run_cli(LOG_SCAN, str(self.dir / "missing")).returncode, 2)

    def test_multiword_quoted_secret_masked_and_unclosed_backslashes_linear_time(self):
        probe = self.dir / "edge.py"
        probe.write_text(
            'logger.info(user_password, password="my super secret passphrase")\n'
            'logger.info(user_token, "' + ("\\" * 120) + '\n',
            encoding="utf-8",
        )
        t0 = time.monotonic()
        res = run_cli(LOG_SCAN, str(probe), "--json")
        elapsed = time.monotonic() - t0
        self.assertEqual(res.returncode, 1, res.stderr)
        self.assertLess(elapsed, 2.0, f"log_scan took {elapsed:.2f}s on unclosed quote + backslashes")
        findings = json.loads(res.stdout)["findings"]
        line1 = next(f for f in findings if f["line"] == 1)
        self.assertNotIn("passphrase", line1["snippet"])
        self.assertNotIn("super secret", line1["snippet"])
        self.assertIn('password="***MASKED***"', line1["snippet"])


if __name__ == "__main__":
    unittest.main()
