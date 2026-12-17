"""Black-box CLI tests for check_ceilings.py and bench_compare.py."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CEILINGS = ROOT / "skills" / "orbyn-workflow" / "scripts" / "check_ceilings.py"
COMPARE = ROOT / "skills" / "orbyn-workflow" / "scripts" / "bench_compare.py"


def run_cli(script: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        check=False,
    )


class CheckCeilingsTests(unittest.TestCase):
    AUTH_RECORD = (
        "# Authorization\n"
        "- Targets: api.example.test\n"
        "- window: 2026-12-17T02:00Z/2026-12-17T03:00Z\n"
        "- max_rps: 20\n"
        "- max_vus: 10\n"
        "- max_duration_s: 600\n"
    )

    def test_valid_bounded_plans_pass(self) -> None:
        staging = run_cli(
            CEILINGS,
            "--env", "staging", "--rps", "10", "--vus", "5", "--duration", "5m",
            "--hosts", "staging.example.test", "--allow-host", "staging.example.test",
        )
        self.assertEqual(staging.returncode, 0, staging.stdout + staging.stderr)
        self.assertIn("OK:", staging.stdout)

        smoke = run_cli(
            CEILINGS,
            "--env", "production", "--smoke", "--rps", "5", "--vus", "1", "--duration", "300",
            "--hosts", "api.example.test", "--allow-host", "api.example.test",
        )
        self.assertEqual(smoke.returncode, 0, smoke.stdout + smoke.stderr)

        with tempfile.TemporaryDirectory() as tmp:
            auth = Path(tmp) / "auth.md"
            auth.write_text(self.AUTH_RECORD, encoding="utf-8")
            prod = run_cli(
                CEILINGS,
                "--env", "production", "--rps", "20", "--vus", "10", "--duration", "600",
                "--auth", str(auth), "--hosts", "api.example.test",
                "--now", "2026-12-17T02:30Z",
            )
            self.assertEqual(prod.returncode, 0, prod.stdout + prod.stderr)

    def test_unbounded_rates_refused(self) -> None:
        for bad_rate in ("0", "inf", "unbounded"):
            proc = run_cli(
                CEILINGS,
                "--env", "staging", "--rps", bad_rate, "--vus", "5", "--duration", "60",
                "--hosts", "staging.example.test", "--allow-host", "staging.example.test",
            )
            self.assertEqual(proc.returncode, 1, f"rate {bad_rate!r} should be refused")
            self.assertIn("REFUSED", proc.stdout)

    def test_wildcard_and_unlisted_hosts_refused(self) -> None:
        wildcard = run_cli(
            CEILINGS,
            "--env", "staging", "--rps", "10", "--vus", "5", "--duration", "60",
            "--hosts", "*.example.test", "--allow-host", "staging.example.test",
        )
        self.assertEqual(wildcard.returncode, 1)
        self.assertIn("wildcard", wildcard.stdout)

        unlisted = run_cli(
            CEILINGS,
            "--env", "staging", "--rps", "10", "--vus", "5", "--duration", "60",
            "--hosts", "other.example.test", "--allow-host", "staging.example.test",
        )
        self.assertEqual(unlisted.returncode, 1)
        self.assertIn("not in --allow-host", unlisted.stdout)

    def test_expired_window_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            auth = Path(tmp) / "auth.md"
            auth.write_text(self.AUTH_RECORD, encoding="utf-8")
            proc = run_cli(
                CEILINGS,
                "--env", "production", "--rps", "10", "--vus", "5", "--duration", "300",
                "--auth", str(auth), "--hosts", "api.example.test",
                "--now", "2026-12-17T04:00Z",
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("outside the authorized window", proc.stdout)

    def test_aggregate_across_agents_breach_refused(self) -> None:
        # Per-agent 15 rps / 6 vus is under staging default (50 / 20), but 4 agents = 60 / 24.
        proc = run_cli(
            CEILINGS,
            "--env", "staging", "--rps", "15", "--vus", "6", "--agents", "4", "--duration", "60",
            "--hosts", "staging.example.test", "--allow-host", "staging.example.test",
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("aggregate rps 60 exceeds the ceiling 50", proc.stdout)
        self.assertIn("aggregate vus 24 exceeds the ceiling 20", proc.stdout)

        self_test = run_cli(CEILINGS, "--self-test")
        self.assertEqual(self_test.returncode, 0, self_test.stdout + self_test.stderr)


class BenchCompareTests(unittest.TestCase):
    def _run_json(self, base: list[float], cand: list[float], *extra: str) -> tuple[int, dict[str, object]]:
        with tempfile.TemporaryDirectory() as tmp:
            bpath = Path(tmp) / "base.json"
            cpath = Path(tmp) / "cand.json"
            bpath.write_text(json.dumps(base), encoding="utf-8")
            cpath.write_text(json.dumps(cand), encoding="utf-8")
            proc = run_cli(COMPARE, str(bpath), str(cpath), "--json", *extra)
            payload = json.loads(proc.stdout) if proc.stdout.strip() else {}
            return proc.returncode, payload

    def test_improvement_passes(self) -> None:
        code, data = self._run_json([100, 102, 99, 101, 100, 103], [70, 72, 71, 69, 70, 71], "--seed", "7")
        self.assertEqual(code, 0)
        self.assertEqual(data["verdict"], "faster")

        # Higher-is-better throughput gain also passes with exit 0.
        code_hi, data_hi = self._run_json(
            [100, 102, 99, 101, 100, 98], [130, 132, 129, 131, 130, 133],
            "--higher-is-better", "--seed", "7",
        )
        self.assertEqual(code_hi, 0)
        self.assertEqual(data_hi["verdict"], "faster")

    def test_regression_exits_one(self) -> None:
        code, data = self._run_json([100, 101, 99, 100, 102, 98], [125, 127, 124, 126, 128, 125], "--seed", "7")
        self.assertEqual(code, 1)
        self.assertEqual(data["verdict"], "slower")

        # Higher-is-better throughput drop exits 1.
        code_hi, data_hi = self._run_json(
            [200, 202, 198, 201, 199, 200], [150, 149, 152, 151, 148, 150],
            "--higher-is-better", "--seed", "7",
        )
        self.assertEqual(code_hi, 1)
        self.assertEqual(data_hi["verdict"], "slower")

    def test_noise_within_ci_or_min_effect(self) -> None:
        code, data = self._run_json(
            [100, 110, 95, 105, 102, 98], [101, 109, 96, 106, 100, 99],
            "--min-effect", "0.05", "--seed", "7",
        )
        self.assertEqual(code, 0)
        self.assertEqual(data["verdict"], "no detectable difference")

        # Small real shift (2%) below --min-effect 5% is also not flagged as regression.
        code_small, data_small = self._run_json(
            [100.0, 100.1, 99.9, 100.0, 100.0, 100.1],
            [102.0, 102.1, 101.9, 102.0, 102.0, 102.1],
            "--min-effect", "0.05", "--seed", "7",
        )
        self.assertEqual(code_small, 0)
        self.assertEqual(data_small["verdict"], "no detectable difference")

    def test_deterministic_seed_and_usage_error(self) -> None:
        base = [100, 104, 98, 101, 103, 99, 102]
        cand = [92, 95, 91, 94, 93, 90, 96]
        _, first = self._run_json(base, cand, "--seed", "123", "--iterations", "500")
        _, second = self._run_json(base, cand, "--seed", "123", "--iterations", "500")
        self.assertEqual(first, second)

        with tempfile.TemporaryDirectory() as tmp:
            short = Path(tmp) / "short.txt"
            short.write_text("10\n11\n12\n", encoding="utf-8")
            proc = run_cli(COMPARE, str(short), str(short))
            self.assertEqual(proc.returncode, 2)
            self.assertIn("at least 5", proc.stderr)


if __name__ == "__main__":
    unittest.main()
