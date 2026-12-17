#!/usr/bin/env python3
# Adapted from Lelekhoa1812/Liam-SKILL.MD (skills/performance-investigation/scripts/bench_compare.py,
# revision 91ccbeb191103efc82cc5c86802b691f188d383b), MIT License.
# Copyright (c) 2026 Lelekhoa1812; Orbyn adaptations by Anh Dang and contributors.
# Full license text: LICENSE-liam-skill-md.txt
"""Compare baseline and candidate benchmark samples with a noise-aware verdict.

Standard library only (Python 3.8+). Reads two sample files and writes to stdout.
It never writes files and never touches the network.

Input: one number per line, or a JSON array of numbers. Blank lines are ignored.
Each side needs at least 5 finite samples.

Method (see ../references/load-and-resilience.md):
  * median, p95, Q1, Q3 and IQR use linear interpolation between order statistics
    (Hyndman and Fan type 7, the NumPy default).
  * The 95% interval is a percentile bootstrap of (candidate median - baseline median),
    resampling each side with replacement. The RNG is seeded, so runs are repeatable.
  * faster / slower are reported only when the whole interval lies beyond --min-effect,
    measured relative to the baseline median. Otherwise the verdict is
    "no detectable difference".

Exit codes: 0 not a regression (faster or no detectable difference),
            1 candidate is slower beyond --min-effect,
            2 usage error or refused input (argparse errors also exit 2).
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence

MIN_SAMPLES = 5
MIN_ITERATIONS = 100
PERCENTILE_METHOD = "linear interpolation between order statistics (Hyndman and Fan type 7)"
EXIT_OK = 0
EXIT_SLOWER = 1
EXIT_USAGE = 2


class UsageError(Exception):
    """Input or argument that cannot be analysed. Exit code 2."""


def percentile(sorted_values: Sequence[float], p: float) -> float:
    """Percentile p (0 to 1) of already-sorted values, linear interpolation."""
    n = len(sorted_values)
    h = (n - 1) * p
    lo = int(math.floor(h))
    hi = min(lo + 1, n - 1)
    return sorted_values[lo] + (h - lo) * (sorted_values[hi] - sorted_values[lo])


def parse_samples(text: str, label: str) -> List[float]:
    stripped = text.strip()
    if not stripped:
        raise UsageError(f"{label}: file is empty")
    if stripped.startswith("["):
        try:
            items = json.loads(stripped)
        except json.JSONDecodeError as exc:
            raise UsageError(f"{label}: invalid JSON ({exc.msg})")
        if not isinstance(items, list):
            raise UsageError(f"{label}: JSON input must be an array")
        for index, item in enumerate(items, 1):
            if isinstance(item, bool) or not isinstance(item, (int, float)):
                raise UsageError(f"{label}: item {index} is not a number: {item!r}")
        values = [float(item) for item in items]
    else:
        values = []
        for number, line in enumerate(text.splitlines(), 1):
            token = line.strip()
            if not token:
                continue
            try:
                values.append(float(token))
            except ValueError:
                raise UsageError(f"{label}: line {number} is not a number: {token!r}")
    for index, value in enumerate(values, 1):
        if not math.isfinite(value):
            raise UsageError(f"{label}: sample {index} is not finite ({value})")
    if len(values) < MIN_SAMPLES:
        raise UsageError(
            f"{label}: {len(values)} samples; at least {MIN_SAMPLES} per side are required"
        )
    return values


def read_samples(path: Path, label: str) -> List[float]:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise UsageError(f"{label}: file not found: {path}")
    except (IsADirectoryError, PermissionError) as exc:
        raise UsageError(f"{label}: cannot read {path}: {exc.strerror}")
    except UnicodeDecodeError:
        raise UsageError(f"{label}: file is not UTF-8 text")
    return parse_samples(text, label)


def summarise(values: Sequence[float]) -> Dict[str, float]:
    ordered = sorted(values)
    q1 = percentile(ordered, 0.25)
    q3 = percentile(ordered, 0.75)
    return {
        "n": len(ordered),
        "median": percentile(ordered, 0.5),
        "p95": percentile(ordered, 0.95),
        "q1": q1,
        "q3": q3,
        "iqr": q3 - q1,
    }


def bootstrap_median_differences(
    baseline: Sequence[float], candidate: Sequence[float], iterations: int, seed: int
) -> List[float]:
    """Sorted bootstrap distribution of (candidate median - baseline median)."""
    rng = random.Random(seed)
    diffs = []
    for _ in range(iterations):
        b = sorted(rng.choices(baseline, k=len(baseline)))
        c = sorted(rng.choices(candidate, k=len(candidate)))
        diffs.append(percentile(c, 0.5) - percentile(b, 0.5))
    diffs.sort()
    return diffs


def compare(
    baseline: Sequence[float],
    candidate: Sequence[float],
    *,
    min_effect: float,
    iterations: int,
    seed: int,
    direction: str,
) -> Dict[str, object]:
    base = summarise(baseline)
    cand = summarise(candidate)
    if base["median"] <= 0:
        raise UsageError("baseline median must be above zero for a relative change")
    diffs = bootstrap_median_differences(baseline, candidate, iterations, seed)
    ci_lo = percentile(diffs, 0.025)
    ci_hi = percentile(diffs, 0.975)
    denom = base["median"]
    rel = (cand["median"] - base["median"]) / denom
    rel_lo = ci_lo / denom
    rel_hi = ci_hi / denom
    # Express the change as "badness": positive means the candidate is worse.
    if direction == "lower":
        bad_lo, bad_hi = rel_lo, rel_hi
    else:
        bad_lo, bad_hi = -rel_hi, -rel_lo
    if bad_lo > min_effect:
        verdict = "slower"
    elif bad_hi < -min_effect:
        verdict = "faster"
    else:
        verdict = "no detectable difference"
    return {
        "direction": "lower is better" if direction == "lower" else "higher is better",
        "percentile_method": PERCENTILE_METHOD,
        "baseline": base,
        "candidate": cand,
        "relative_change": rel,
        "difference_ci95_absolute": [ci_lo, ci_hi],
        "difference_ci95_relative": [rel_lo, rel_hi],
        "min_effect": min_effect,
        "iterations": iterations,
        "seed": seed,
        "verdict": verdict,
        "exit_code": EXIT_SLOWER if verdict == "slower" else EXIT_OK,
    }


def render_text(result: Dict[str, object]) -> str:
    base = result["baseline"]
    cand = result["candidate"]
    lo, hi = result["difference_ci95_relative"]
    lines = [
        f"direction: {result['direction']}",
        f"percentiles: {result['percentile_method']}",
        f"{'':<12}{'n':>6}{'median':>14}{'p95':>14}{'IQR':>14}",
        f"{'baseline':<12}{base['n']:>6}{base['median']:>14.6g}{base['p95']:>14.6g}{base['iqr']:>14.6g}",
        f"{'candidate':<12}{cand['n']:>6}{cand['median']:>14.6g}{cand['p95']:>14.6g}{cand['iqr']:>14.6g}",
        f"relative change of median: {result['relative_change'] * 100:+.2f}%",
        f"95% CI of relative change: [{lo * 100:+.2f}%, {hi * 100:+.2f}%] "
        f"(bootstrap, {result['iterations']} iterations, seed {result['seed']})",
        f"minimum effect: {result['min_effect'] * 100:.2f}%",
        f"verdict: {result['verdict']}",
    ]
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Compare baseline and candidate benchmark samples (one number per line, or a "
            "JSON array). Prints n, median, p95 (linear interpolation), IQR, a bootstrap "
            "95% CI for the difference in medians, the relative change and a verdict. "
            "Exit 0: not a regression. Exit 1: candidate slower beyond --min-effect. "
            "Exit 2: usage error or input refused (fewer than 5 samples, non-numeric)."
        )
    )
    parser.add_argument("baseline", type=Path, help="file of baseline samples")
    parser.add_argument("candidate", type=Path, help="file of candidate samples")
    parser.add_argument(
        "--min-effect", type=float, default=0.05,
        help="smallest relative change that counts, as a fraction (default 0.05 = 5%%)",
    )
    parser.add_argument(
        "--iterations", type=int, default=10000,
        help="bootstrap resamples, at least 100 (default 10000)",
    )
    parser.add_argument("--seed", type=int, default=0, help="RNG seed for the bootstrap (default 0)")
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--lower-is-better", dest="direction", action="store_const", const="lower",
        help="metric is a cost such as latency, memory or bundle size (default)",
    )
    group.add_argument(
        "--higher-is-better", dest="direction", action="store_const", const="higher",
        help="metric is a gain such as throughput; 'slower' then means lower throughput",
    )
    parser.set_defaults(direction="lower")
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if not math.isfinite(args.min_effect) or args.min_effect < 0:
            raise UsageError("--min-effect must be a finite number of zero or more")
        if args.iterations < MIN_ITERATIONS:
            raise UsageError(f"--iterations must be at least {MIN_ITERATIONS}")
        baseline = read_samples(args.baseline, "baseline")
        candidate = read_samples(args.candidate, "candidate")
        result = compare(
            baseline,
            candidate,
            min_effect=args.min_effect,
            iterations=args.iterations,
            seed=args.seed,
            direction=args.direction,
        )
    except UsageError as exc:
        print(f"bench_compare: error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(render_text(result))
    return int(result["exit_code"])


if __name__ == "__main__":
    sys.exit(main())
