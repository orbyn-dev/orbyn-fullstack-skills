#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Lelekhoa1812 (Liam-SKILL.MD)
# Adapted for Orbyn Engineering by Anh Dang and contributors.
# See LICENSE-liam-skill-md.txt in this directory for the full MIT notice.
"""Validate a security findings ledger and report remediation deadlines.

Usage:
    findings_ledger.py LEDGER [--gate] [--today YYYY-MM-DD] [--sla critical=7,high=30]
                       [--max-acceptance-days 365] [--root REPO] [--json]

LEDGER is a JSON file (a list of findings, or an object with a "findings" list and an
optional "sla_days" object) or a CSV file with one finding per row. Core fields:
id, source, class, severity, status, opened, fix_ref, regression_test,
preventive_control (or no_control_reason), fixer, verifier, rotation, secret_exposed,
evidence, owner, reason, expiry, duplicate_of.

The checker reports:

- a finding with no id, a repeated id, or no source, class, severity or status;
- a severity or status outside the allowed set, including "closed" or "resolved", which
  hide whether anyone independent looked at the fix;
- a class that looks like a CWE id but is malformed (for example "CWE79");
- fixed or verified without a fix reference, a regression test path, and a preventive
  control or a reason there is none; a "control" that is only review or training;
- a regression test path that does not exist under --root (or escapes it), when --root is given;
- verified without a fixer, without a verifier, or with the fixer as the verifier;
- a leaked-secret finding (CWE-798, CWE-259, CWE-321, or secret_exposed true) marked
  fixed or verified with no rotation record, because deleting a secret does not revoke it;
- false-positive without evidence, or with evidence that only restates the verdict;
- accepted-risk without an owner, a reason or an expiry, with an expiry that has passed,
  or with an expiry further ahead than --max-acceptance-days;
- duplicate without duplicate_of, pointing at itself, at a missing id, or into a cycle;
- an open, triaged or fixing finding without an opened date, or with one in the future;
- SLA breaches: open, triaged or fixing findings older than their severity's SLA.

Exit codes:
    0  no problems (in --gate mode: also no critical or high finding past its SLA)
    1  problems found (field problems always; critical or high SLA breaches with --gate)
    2  usage or input error (missing file, unreadable JSON or CSV, bad option)

Standard library only. No network access.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import re
import sys
from pathlib import Path

SEVERITIES = ["critical", "high", "medium", "low", "info"]
SEVERITY_ALIASES = {
    "crit": "critical",
    "moderate": "medium",
    "med": "medium",
    "informational": "info",
    "information": "info",
}
STATUSES = [
    "open",
    "triaged",
    "fixing",
    "fixed",
    "verified",
    "false-positive",
    "accepted-risk",
    "duplicate",
]
STATUS_ALIASES = {
    "false_positive": "false-positive",
    "falsepositive": "false-positive",
    "accepted_risk": "accepted-risk",
    "risk-accepted": "accepted-risk",
    "in-progress": "fixing",
    "in_progress": "fixing",
}
NOT_STATUSES = {
    "closed": "use fixed once the change merges, then verified once someone else confirms it",
    "resolved": "use fixed once the change merges, then verified once someone else confirms it",
    "done": "use fixed once the change merges, then verified once someone else confirms it",
    "wontfix": "use accepted-risk with an owner, a reason and an expiry, or false-positive with evidence",
    "won't fix": "use accepted-risk with an owner, a reason and an expiry, or false-positive with evidence",
    "ignored": "use accepted-risk with an owner, a reason and an expiry, or false-positive with evidence",
}
OPEN_STATUSES = {"open", "triaged", "fixing"}
DEFAULT_SLA_DAYS = {"critical": 7, "high": 30, "medium": 90, "low": 180}
GATE_SEVERITIES = {"critical", "high"}
SECRET_CWES = {"CWE-798", "CWE-259", "CWE-321"}

PLACEHOLDERS = {
    "", "-", "--", "?", "n/a", "na", "none", "null", "nil", "tbd", "tbc", "todo", "unknown",
    "pending", "x", ".",
}
VERDICT_ONLY_EVIDENCE = {
    "false positive", "fp", "not a bug", "not exploitable", "not vulnerable", "not applicable",
    "scanner noise", "noise", "safe", "not an issue", "no issue", "invalid", "by design",
    "low confidence", "not reachable", "unreachable", "test code", "ok",
}
WEAK_CONTROL = re.compile(
    r"^(?:(?:manual|peer|careful|more|extra|better|security)\s+)?(?:code\s+)?reviews?(?:ed)?$"
    r"|^(?:developer\s+|security\s+)?(?:training|education|awareness)$"
    r"|^be\s+(?:more\s+)?careful$"
    r"|^(?:documentation|docs|documented|a\s+comment|comment(?:ed)?)$",
    re.IGNORECASE,
)
CWE_LIKE = re.compile(r"^\s*cwe", re.IGNORECASE)
CWE_OK = re.compile(r"^CWE-\d+$")
TRUE_WORDS = {"true", "yes", "y", "1"}


class InputError(Exception):
    """The ledger or an option could not be read."""


def text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value).strip()


def missing(value: object) -> bool:
    return text(value).lower() in PLACEHOLDERS


def truthy(value: object) -> bool:
    if isinstance(value, bool):
        return value
    return text(value).lower() in TRUE_WORDS


def parse_date(value: str) -> dt.date | None:
    try:
        return dt.date.fromisoformat(value[:10])
    except ValueError:
        return None


def parse_sla(spec: str) -> dict[str, int]:
    result: dict[str, int] = {}
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise InputError(f"--sla entry {part!r} is not severity=days")
        name, _, days = part.partition("=")
        name = SEVERITY_ALIASES.get(name.strip().lower(), name.strip().lower())
        if name not in SEVERITIES:
            raise InputError(f"--sla severity {name!r} is not one of {', '.join(SEVERITIES)}")
        try:
            number = int(days)
        except ValueError as exc:
            raise InputError(f"--sla days for {name} must be a whole number") from exc
        if number < 0:
            raise InputError(f"--sla days for {name} must not be negative")
        result[name] = number
    return result


def load_ledger(path: Path) -> tuple[list[dict], dict[str, int]]:
    if not path.is_file():
        raise InputError(f"{path}: no such file")
    try:
        raw = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise InputError(f"{path}: cannot read ({exc})") from exc
    if path.suffix.lower() == ".csv":
        reader = csv.DictReader(raw.splitlines())
        if not reader.fieldnames:
            raise InputError(f"{path}: CSV has no header row")
        headers = [h.strip() for h in reader.fieldnames if h]
        if "id" not in headers or "status" not in headers:
            raise InputError(f"{path}: CSV header must include at least id and status")
        rows = []
        for row in reader:
            clean = {(k or "").strip(): v for k, v in row.items() if k}
            if any(text(v) for v in clean.values()):
                rows.append(clean)
        return rows, {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise InputError(f"{path}: not valid JSON ({exc.msg} at line {exc.lineno})") from exc
    sla: dict[str, int] = {}
    if isinstance(data, dict):
        file_sla = data.get("sla_days") or {}
        if not isinstance(file_sla, dict):
            raise InputError(f"{path}: sla_days must be an object of severity to days")
        sla = parse_sla(",".join(f"{k}={v}" for k, v in file_sla.items()))
        data = data.get("findings")
    if not isinstance(data, list):
        raise InputError(f"{path}: expected a list of findings or an object with a findings list")
    for index, item in enumerate(data):
        if not isinstance(item, dict):
            raise InputError(f"{path}: finding {index + 1} is not an object")
    return data, sla


def norm_severity(value: object) -> str:
    word = text(value).lower()
    return SEVERITY_ALIASES.get(word, word)


def norm_status(value: object) -> str:
    word = text(value).lower()
    return STATUS_ALIASES.get(word, word)


def test_path_exists(root: Path, value: str) -> bool:
    candidate = re.split(r"::|#|:(?=\D)|\s", value, maxsplit=1)[0]
    if not candidate:
        return False
    root_resolved = root.resolve()
    target = (root_resolved / candidate).resolve()
    return target.is_relative_to(root_resolved) and target.exists()


def is_secret_finding(finding: dict) -> bool:
    cls = text(finding.get("class")).upper()
    return cls in SECRET_CWES or truthy(finding.get("secret_exposed"))


def check_fix_fields(fid: str, finding: dict, root: Path | None, problems: list[dict]) -> None:
    def add(message: str) -> None:
        problems.append({"id": fid, "problem": message})

    if missing(finding.get("fix_ref")):
        add("needs fix_ref: the commit, pull request or change that fixed it")
    test = text(finding.get("regression_test"))
    if missing(test):
        add("needs regression_test: the path of a test that failed before the fix")
    elif root is not None and not test_path_exists(root, test):
        add(f"regression_test {test!r} does not exist under {root}")
    control = text(finding.get("preventive_control"))
    if missing(control):
        if missing(finding.get("no_control_reason")):
            add("needs preventive_control (a rule, type, wrapper or CI gate) or no_control_reason")
    elif WEAK_CONTROL.match(control):
        add(
            f"preventive_control {control!r} does not stop the class coming back; name a lint or "
            "static rule, a type, a safe wrapper or a CI gate, or give no_control_reason"
        )
    if is_secret_finding(finding) and missing(finding.get("rotation")):
        add(
            "leaked secret needs rotation: the record of revoking and replacing it; "
            "removing it from the code leaves it valid and in history"
        )


def check_finding(
    finding: dict,
    ids: set[str],
    by_id: dict[str, dict],
    today: dt.date,
    max_accept: int,
    root: Path | None,
    problems: list[dict],
) -> None:
    fid = text(finding.get("id")) or "(no id)"

    def add(message: str) -> None:
        problems.append({"id": fid, "problem": message})

    for field in ("source", "class", "severity", "status"):
        if missing(finding.get(field)):
            add(f"needs {field}")
    cls = text(finding.get("class"))
    if cls and CWE_LIKE.match(cls) and not CWE_OK.match(cls.upper()):
        add(f"class {cls!r} looks like a CWE id but is not in the form CWE-<number>")
    severity = norm_severity(finding.get("severity"))
    if severity and severity not in PLACEHOLDERS and severity not in SEVERITIES:
        add(f"severity {severity!r} is not one of {', '.join(SEVERITIES)}")
    raw_status = text(finding.get("status")).lower()
    status = norm_status(raw_status)
    if raw_status in NOT_STATUSES:
        add(f"status {raw_status!r} is not a ledger status: {NOT_STATUSES[raw_status]}")
        return
    if status and status not in PLACEHOLDERS and status not in STATUSES:
        add(f"status {status!r} is not one of {', '.join(STATUSES)}")
        return

    if status in OPEN_STATUSES:
        opened_text = text(finding.get("opened"))
        if missing(opened_text):
            add("needs opened (YYYY-MM-DD) so its deadline can be tracked")
        else:
            opened = parse_date(opened_text)
            if opened is None:
                add(f"opened {opened_text!r} is not a date in the form YYYY-MM-DD")
            elif opened > today:
                add(f"opened {opened_text} is in the future")

    if status in {"fixed", "verified"}:
        check_fix_fields(fid, finding, root, problems)

    if status == "verified":
        fixer = text(finding.get("fixer"))
        verifier = text(finding.get("verifier"))
        if missing(fixer):
            add("verified needs fixer, so the verifier can be shown to be someone else")
        if missing(verifier):
            add("verified needs verifier: who confirmed the fix independently")
        if not missing(fixer) and not missing(verifier) and fixer.casefold() == verifier.casefold():
            add(f"verifier {verifier!r} is the fixer; verification must come from someone else")

    if status == "false-positive":
        evidence = text(finding.get("evidence"))
        if missing(evidence):
            add("false-positive needs evidence: the control, the unreachable path or the test that shows it")
        elif evidence.lower().rstrip(".!") in VERDICT_ONLY_EVIDENCE:
            add(
                f"evidence {evidence!r} restates the verdict; cite the control, file and line, or the "
                "test that shows the input cannot reach the sink"
            )

    if status == "accepted-risk":
        for field, why in (
            ("owner", "the person who accepts the risk"),
            ("reason", "why it is not fixed now"),
            ("expiry", "the date the acceptance must be reviewed"),
        ):
            if missing(finding.get(field)):
                add(f"accepted-risk needs {field}: {why}")
        expiry_text = text(finding.get("expiry"))
        if not missing(expiry_text):
            expiry = parse_date(expiry_text)
            if expiry is None:
                add(f"expiry {expiry_text!r} is not a date in the form YYYY-MM-DD")
            elif expiry < today:
                add(f"acceptance expired on {expiry_text}; review it, fix it or renew it with a new owner sign-off")
            elif (expiry - today).days > max_accept:
                add(
                    f"expiry {expiry_text} is {(expiry - today).days} days away, more than "
                    f"{max_accept}; an acceptance with no near review date is a silent wontfix"
                )

    if status == "duplicate":
        target = text(finding.get("duplicate_of"))
        if missing(target):
            add("duplicate needs duplicate_of: the id it repeats")
        elif target == fid:
            add("duplicate_of points at itself")
        elif target not in ids:
            add(f"duplicate_of {target!r} is not an id in this ledger")
        else:
            seen = {fid}
            current = target
            while current in by_id and norm_status(by_id[current].get("status")) == "duplicate":
                if current in seen:
                    add(f"duplicate_of chain from {fid} loops back on itself")
                    break
                seen.add(current)
                current = text(by_id[current].get("duplicate_of"))


def sla_breaches(findings: list[dict], sla: dict[str, int], today: dt.date) -> list[dict]:
    breaches = []
    for finding in findings:
        status = norm_status(finding.get("status"))
        severity = norm_severity(finding.get("severity"))
        if status not in OPEN_STATUSES or severity not in sla:
            continue
        opened = parse_date(text(finding.get("opened")))
        if opened is None or opened > today:
            continue
        age = (today - opened).days
        if age > sla[severity]:
            breaches.append(
                {
                    "id": text(finding.get("id")) or "(no id)",
                    "severity": severity,
                    "status": status,
                    "age_days": age,
                    "sla_days": sla[severity],
                    "overdue_days": age - sla[severity],
                }
            )
    breaches.sort(key=lambda b: (SEVERITIES.index(b["severity"]), -b["overdue_days"]))
    return breaches


def check_ledger(
    findings: list[dict],
    today: dt.date,
    sla: dict[str, int] | None = None,
    max_accept: int = 365,
    root: Path | None = None,
) -> dict:
    sla_days = dict(DEFAULT_SLA_DAYS)
    sla_days.update(sla or {})
    problems: list[dict] = []
    counts: dict[str, int] = {}
    ids: set[str] = set()
    by_id: dict[str, dict] = {}
    for finding in findings:
        fid = text(finding.get("id"))
        if not fid:
            continue
        if fid in by_id:
            problems.append({"id": fid, "problem": "id appears more than once; keep the original ids unique"})
        else:
            by_id[fid] = finding
            ids.add(fid)
    for finding in findings:
        if not text(finding.get("id")):
            problems.append({"id": "(no id)", "problem": "finding has no id; keep the source's id unchanged"})
        check_finding(finding, ids, by_id, today, max_accept, root, problems)
        status = norm_status(finding.get("status")) or "(none)"
        counts[status] = counts.get(status, 0) + 1
    breaches = sla_breaches(findings, sla_days, today)
    return {
        "today": today.isoformat(),
        "findings": len(findings),
        "by_status": dict(sorted(counts.items())),
        "sla_days": sla_days,
        "problems": problems,
        "sla_breaches": breaches,
        "gate_breaches": [b for b in breaches if b["severity"] in GATE_SEVERITIES],
        "awaiting_verification": sorted(
            text(f.get("id")) for f in findings if norm_status(f.get("status")) == "fixed"
        ),
    }


def render(report: dict, gate: bool) -> str:
    lines = [f"{report['findings']} findings checked on {report['today']}."]
    if report["by_status"]:
        lines.append("By status: " + ", ".join(f"{k} {v}" for k, v in report["by_status"].items()))
    if report["problems"]:
        lines.append("")
        lines.append(f"Problems ({len(report['problems'])}):")
        lines.extend(f"  {p['id']}: {p['problem']}" for p in report["problems"])
    if report["sla_breaches"]:
        lines.append("")
        lines.append(f"Past SLA ({len(report['sla_breaches'])}):")
        for b in report["sla_breaches"]:
            mark = " [gate]" if gate and b["severity"] in GATE_SEVERITIES else ""
            lines.append(
                f"  {b['id']}: {b['severity']}, {b['status']}, {b['age_days']} days old, "
                f"SLA {b['sla_days']}, {b['overdue_days']} over{mark}"
            )
    if report["awaiting_verification"]:
        lines.append("")
        lines.append("Fixed, awaiting independent verification: " + ", ".join(report["awaiting_verification"]))
    if not report["problems"] and not report["sla_breaches"]:
        lines.append("No problems.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate a security findings ledger (JSON or CSV) and report SLA breaches.",
        epilog="Exit codes: 0 ok, 1 problems found, 2 usage or input error.",
    )
    parser.add_argument("ledger", help="path to the ledger (.json or .csv)")
    parser.add_argument("--gate", action="store_true", help="also fail when a critical or high finding is open past its SLA")
    parser.add_argument("--today", help="date to measure against, YYYY-MM-DD (default: today)")
    parser.add_argument("--sla", default="", help="override SLA days, for example critical=3,high=14")
    parser.add_argument("--max-acceptance-days", type=int, default=365, help="longest accepted-risk expiry allowed (default 365)")
    parser.add_argument("--root", help="repository root; when given, regression_test paths must exist under it")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    args = parser.parse_args(argv)

    try:
        if args.today:
            today = parse_date(args.today)
            if today is None:
                raise InputError(f"--today {args.today!r} is not a date in the form YYYY-MM-DD")
        else:
            today = dt.date.today()
        if args.max_acceptance_days < 0:
            raise InputError("--max-acceptance-days must not be negative")
        root = Path(args.root) if args.root else None
        if root is not None and not root.is_dir():
            raise InputError(f"--root {root} is not a folder")
        findings, file_sla = load_ledger(Path(args.ledger))
        sla = dict(file_sla)
        sla.update(parse_sla(args.sla))
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    report = check_ledger(findings, today, sla, args.max_acceptance_days, root)
    failed = bool(report["problems"]) or (args.gate and bool(report["gate_breaches"]))
    report["gate"] = args.gate
    report["result"] = "fail" if failed else "pass"
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(render(report, args.gate))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
