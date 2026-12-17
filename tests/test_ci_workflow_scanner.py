"""Unit tests for the GitHub Actions supply-chain workflow scanner."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCANNER = ROOT / "skills/orbyn-ci-design/scripts/workflow_scan.py"
PINNED_SHA = "a" * 40


def run_scanner(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-B", str(SCANNER), *args],
        capture_output=True, text=True, check=False,
    )


class WorkflowScannerTests(unittest.TestCase):
    def _scan_one(self, name: str, content: str, *extra: str) -> subprocess.CompletedProcess:
        with tempfile.TemporaryDirectory() as tmp:
            wf_dir = Path(tmp) / ".github" / "workflows"
            wf_dir.mkdir(parents=True)
            wf_path = wf_dir / name
            wf_path.write_text(content, encoding="utf-8")
            return run_scanner(str(wf_path), *extra)

    def test_clean_pinned_readonly_workflow_passes(self) -> None:
        wf = (
            f"name: CI\non: pull_request\npermissions:\n  contents: read\njobs:\n  test:\n"
            f"    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@{PINNED_SHA}\n"
            f"        with:\n          persist-credentials: false\n      - run: echo ok\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            wf_dir = Path(tmp) / ".github" / "workflows"
            wf_dir.mkdir(parents=True)
            (wf_dir / "ci.yml").write_text(wf, encoding="utf-8")
            proc = run_scanner(tmp, "--format", "json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["files_scanned"], 1)
        self.assertEqual((report["actions_pinned_to_sha"], report["actions_references_checked"]), (1, 1))
        self.assertEqual(report["findings"], [])

    def test_catches_prt_head_checkout_and_script_injection(self) -> None:
        wf = (
            f"name: PR Target\non: [pull_request_target]\npermissions:\n  contents: read\njobs:\n  greet:\n"
            f"    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@{PINNED_SHA}\n"
            f"        with:\n          ref: ${{{{ github.event.pull_request.head.sha }}}}\n"
            f"          persist-credentials: false\n      - run: |\n"
            f"          echo \"${{{{ github.event.pull_request.title }}}}\"\n"
        )
        proc = self._scan_one("prt.yml", wf, "--format", "json")
        self.assertEqual(proc.returncode, 1)
        rules = {f["rule"]: f["severity"] for f in json.loads(proc.stdout)["findings"]}
        self.assertEqual(rules.get("PRT-HEAD-CHECKOUT"), "critical")
        self.assertEqual(rules.get("INJECT-RUN"), "critical")

    def test_catches_write_all_unpinned_tag_and_persist_creds(self) -> None:
        wf = (
            "name: Release\non: push\npermissions: write-all\njobs:\n  build:\n"
            "    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@v4\n"
        )
        proc = self._scan_one("release.yml", wf, "--format", "json")
        self.assertEqual(proc.returncode, 1)
        rules = {f["rule"]: f["severity"] for f in json.loads(proc.stdout)["findings"]}
        self.assertEqual(rules.get("PERM-WRITE-ALL"), "high")
        self.assertEqual(rules.get("ACTION-UNPINNED"), "high")
        self.assertEqual(rules.get("CHECKOUT-PERSIST-CREDS"), "low")

    def test_cloud_keys_and_secret_echo_never_leak_raw_literals(self) -> None:
        sentinel = "TOP_SECRET_LITERAL_987654321"
        wf = (
            f"name: Deploy\non: push\npermissions:\n  contents: read\n  id-token: write\njobs:\n  deploy:\n"
            f"    runs-on: ubuntu-latest\n    env:\n"
            f"      AWS_SECRET_ACCESS_KEY: \"${{{{ secrets.AWS_SECRET }}}} # {sentinel}\"\n"
            f"    steps:\n      - uses: actions/checkout@{PINNED_SHA}\n"
            f"        with:\n          persist-credentials: false\n"
            f"      - run: echo \"${{{{ secrets.DEPLOY_TOKEN }}}}\" {sentinel}\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            wf_path = Path(tmp) / "deploy.yml"
            out_path = Path(tmp) / "report.txt"
            wf_path.write_text(wf, encoding="utf-8")
            proc = run_scanner(str(wf_path), "--out", str(out_path))
            out_text = out_path.read_text(encoding="utf-8")
        self.assertEqual(proc.returncode, 1)
        for rule in ("CLOUD-LONG-LIVED-KEY", "SECRET-ECHO", "OIDC-PRESENT"):
            self.assertIn(rule, proc.stdout)
        self.assertNotIn(sentinel, proc.stdout)
        self.assertNotIn(sentinel, out_text)

    def test_parser_limits_not_scanned_and_error_exit_codes(self) -> None:
        anchor_wf = (
            f"name: Anchors\non: push\npermissions:\n  contents: read\ndefaults: &defs\n"
            f"  run: {{shell: bash}}\njobs:\n  check:\n    runs-on: ubuntu-latest\n    steps:\n"
            f"      - uses: actions/checkout@{PINNED_SHA}\n        with:\n          persist-credentials: false\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            self.assertEqual(run_scanner(str(base)).returncode, 3)
            self.assertEqual(run_scanner(str(base / "missing.yml")).returncode, 2)
            anchor_path = base / "anchors.yml"
            anchor_path.write_text(anchor_wf, encoding="utf-8")
            proc = run_scanner(str(anchor_path), "--format", "json")
            self.assertEqual(proc.returncode, 0)
            self.assertIn("PARSER-LIMIT", {f["rule"] for f in json.loads(proc.stdout)["findings"]})
            bad_path = base / "bad.yml"
            bad_path.write_text("jobs:\n\tbad: true\n", encoding="utf-8")
            bad_proc = run_scanner(str(bad_path), "--format", "json")
            self.assertEqual(bad_proc.returncode, 1)
            self.assertIn("NOT-SCANNED", {f["rule"] for f in json.loads(bad_proc.stdout)["findings"]})
            self.assertEqual(run_scanner(str(anchor_path), "--out", str(base)).returncode, 2)


if __name__ == "__main__":
    unittest.main()
