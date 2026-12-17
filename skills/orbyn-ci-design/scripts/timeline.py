#!/usr/bin/env python3
"""Build a UTC incident timeline, durations and comms-gap report from a JSONL event log.

Adapted from Lelekhoa1812 (Liam-SKILL.MD, MIT license; see LICENSE-liam-skill-md.txt)
with Orbyn Engineering adaptations.
Copyright (c) 2026 Lelekhoa1812
Copyright (c) 2026 Anh Dang and Orbyn contributors

Standard library only (Python 3.8+). No network. Writes only to the file named by
--out, and only when the log is valid. Reads nothing except the event log.

Input: one JSON object per line. Blank lines are skipped.

    {"ts": "2026-12-09T03:15:00+00:00", "kind": "detected", "text": "Alert fired", "who": "on-call"}

    ts    ISO-8601 with a UTC offset (+HH:MM, or Z). Naive timestamps are rejected.
    kind  one of impact_start, detected, declared, mitigated, resolved, action, note, comms
    text  non-empty string
    who   optional string

Exit codes: 0 valid, 1 validation problems, 2 usage or I/O error.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

KINDS = ("impact_start", "detected", "declared", "mitigated", "resolved", "action", "note", "comms")
CLOSED_REQUIRED = ("impact_start", "detected", "declared", "mitigated", "resolved")
DEFAULT_CADENCE = 30


@dataclass
class Event:
    line: int
    ts: datetime
    kind: str
    text: str
    who: Optional[str]


def parse_ts(value: object) -> datetime:
    """Return the timestamp in UTC. Raise ValueError if it is not ISO-8601 with an offset."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("ts must be a non-empty string")
    text = value.strip()
    if text[-1] in "Zz":
        text = text[:-1] + "+00:00"
    parsed = datetime.fromisoformat(text)  # raises ValueError on malformed input
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("ts must include a UTC offset, for example +10:00 or Z")
    return parsed.astimezone(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def load_events(path: Path) -> Tuple[List[Event], List[str], List[str]]:
    """Parse the log. Return (events in file order, problems, warnings)."""
    events: List[Event] = []
    problems: List[str] = []
    warnings: List[str] = []
    with path.open(encoding="utf-8") as handle:
        for number, raw in enumerate(handle, start=1):
            if not raw.strip():
                continue
            try:
                record = json.loads(raw)
            except json.JSONDecodeError as exc:
                problems.append(f"line {number}: not valid JSON ({exc.msg})")
                continue
            if not isinstance(record, dict):
                problems.append(f"line {number}: each line must be a JSON object")
                continue
            line_ok = True
            try:
                ts = parse_ts(record.get("ts"))
            except ValueError as exc:
                problems.append(f"line {number}: {exc}")
                line_ok = False
            kind = record.get("kind")
            if kind not in KINDS:
                problems.append(f"line {number}: kind must be one of {', '.join(KINDS)}; got {kind!r}")
                line_ok = False
            text = record.get("text")
            if not isinstance(text, str) or not text.strip():
                problems.append(f"line {number}: text must be a non-empty string")
                line_ok = False
            who = record.get("who")
            if who is not None and not isinstance(who, str):
                problems.append(f"line {number}: who must be a string when present")
                line_ok = False
            if line_ok:
                events.append(Event(number, ts, kind, text.strip(), who))
    if not events and not problems:
        problems.append("the log holds no events")
    return events, problems, warnings


def first(events: List[Event], kind: str) -> Optional[Event]:
    matches = [event for event in events if event.kind == kind]
    return matches[0] if matches else None


def check(events: List[Event], phase: str, problems: List[str], warnings: List[str]) -> List[Event]:
    """Apply ordering and lifecycle rules. Return events sorted by time."""
    times = [event.ts for event in events]
    if times != sorted(times):
        warnings.append("events were out of order in the file; sorted by timestamp")
    ordered = sorted(events, key=lambda event: (event.ts, event.line))

    declared_count = sum(1 for event in ordered if event.kind == "declared")
    if declared_count != 1:
        problems.append(f"exactly one 'declared' event is required; found {declared_count}")

    impact = first(ordered, "impact_start")
    detected = first(ordered, "detected")
    declared = first(ordered, "declared")
    mitigated = first(ordered, "mitigated")
    resolved = first(ordered, "resolved")

    if phase == "closed":
        for kind in CLOSED_REQUIRED:
            if first(ordered, kind) is None:
                problems.append(f"phase 'closed' requires a '{kind}' event")

    if impact and detected and detected.ts < impact.ts:
        problems.append("'detected' is earlier than 'impact_start'")
    if detected and declared and detected.ts > declared.ts:
        problems.append("'detected' is later than 'declared'")
    if mitigated and resolved and mitigated.ts > resolved.ts:
        problems.append("'mitigated' is later than 'resolved'")
    if impact:
        early = [event for event in ordered if event.ts < impact.ts]
        if early:
            warnings.append(f"{len(early)} event(s) recorded before 'impact_start'; check their timestamps")
    if resolved:
        later = [event for event in ordered if event.ts > resolved.ts]
        if later:
            warnings.append(f"{len(later)} event(s) recorded after 'resolved'")
    return ordered


def seconds_between(start: Optional[Event], end: Optional[Event]) -> Optional[int]:
    if start is None or end is None:
        return None
    return int((end.ts - start.ts).total_seconds())


def durations(ordered: List[Event]) -> Dict[str, Optional[int]]:
    impact = first(ordered, "impact_start")
    detected = first(ordered, "detected")
    declared = first(ordered, "declared")
    mitigated = first(ordered, "mitigated")
    resolved = first(ordered, "resolved")
    return {
        "time_to_detect_s": seconds_between(impact, detected),
        "time_to_declare_s": seconds_between(detected, declared),
        "time_to_mitigate_s": seconds_between(impact, mitigated),
        "time_to_resolve_s": seconds_between(impact, resolved),
    }


def comms_gaps(ordered: List[Event], cadence: int) -> List[dict]:
    """Gaps longer than cadence minutes between declaration, comms events and resolution.

    The trailing gap after the last update is not measured for an open incident,
    because it depends on the current time and this script never reads the clock.
    """
    declared = first(ordered, "declared")
    resolved = first(ordered, "resolved")
    if declared is None:
        return []
    end = resolved.ts if resolved else None
    marks = [declared.ts]
    marks += [e.ts for e in ordered if e.kind == "comms" and e.ts >= declared.ts and (end is None or e.ts <= end)]
    if end is not None:
        marks.append(end)
    gaps = []
    for start, stop in zip(marks, marks[1:]):
        minutes = (stop - start).total_seconds() / 60.0
        if minutes > cadence:
            gaps.append({"from": iso(start), "to": iso(stop), "minutes": round(minutes, 1)})
    return gaps


def fmt_duration(value: Optional[int]) -> str:
    if value is None:
        return "not recorded"
    hours, rest = divmod(value, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}"


DURATION_LABELS = [
    ("time_to_detect_s", "Time to detect (impact start to detected)"),
    ("time_to_declare_s", "Time to declare (detected to declared)"),
    ("time_to_mitigate_s", "Time to mitigate (impact start to mitigated)"),
    ("time_to_resolve_s", "Time to resolve (impact start to resolved)"),
]


def cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def timeline_rows(ordered: List[Event]) -> List[str]:
    rows = ["| Time (UTC) | Kind | Who | Event |", "| --- | --- | --- | --- |"]
    for event in ordered:
        rows.append(f"| {iso(event.ts)} | {event.kind} | {cell(event.who or '')} | {cell(event.text)} |")
    return rows


def render_timeline(ordered: List[Event], phase: str, cadence: int, dur: dict, gaps: List[dict], warnings: List[str]) -> str:
    out = ["# Incident timeline (UTC)", "", f"Phase: {phase}. Events: {len(ordered)}. Comms cadence: {cadence} minutes.", ""]
    out += ["## Durations", "", "| Measure | Value |", "| --- | --- |"]
    for key, label in DURATION_LABELS:
        out.append(f"| {label} | {fmt_duration(dur[key])} |")
    out += ["", "## Timeline", ""] + timeline_rows(ordered) + [""]
    out += [f"## Communication gaps over {cadence} minutes", ""]
    out += [f"- {g['from']} to {g['to']}: {g['minutes']} minutes" for g in gaps] or ["None."]
    if warnings:
        out += ["", "## Warnings", ""] + [f"- {w}" for w in warnings]
    return "\n".join(out) + "\n"


def render_postmortem(ordered: List[Event], phase: str, cadence: int, dur: dict, gaps: List[dict], warnings: List[str]) -> str:
    impact = first(ordered, "impact_start")
    resolved = first(ordered, "resolved")
    impact_text = iso(impact.ts) if impact else "<not recorded>"
    resolved_text = iso(resolved.ts) if resolved else "<not recorded>"
    out = [
        "# Postmortem: <incident title>",
        "",
        "Status: draft. Blameless: describe systems and decisions, not people.",
        "",
        f"- Impact start: {impact_text}",
        f"- Resolved: {resolved_text}",
        "- Severity: <set from user impact>",
        "- Incident lead: <name>",
        "- Review window closes: <date set by policy>",
        "",
        "## Summary",
        "",
        "<Two or three sentences: what users saw, how long, how it was stopped.>",
        "",
        "## Impact",
        "",
        "<Who was affected, how many, which functions, any data loss or exposure, customer-facing commitments breached.>",
        "",
        "## Durations",
        "",
        "| Measure | Value |",
        "| --- | --- |",
    ]
    out += [f"| {label} | {fmt_duration(dur[key])} |" for key, label in DURATION_LABELS]
    out += ["", "## Timeline", ""] + timeline_rows(ordered) + [""]
    out += [f"## Communication gaps over {cadence} minutes", ""]
    out += [f"- {g['from']} to {g['to']}: {g['minutes']} minutes" for g in gaps] or ["None."]
    out += [
        "",
        "## Contributing factors",
        "",
        "<List each condition that had to be true for the impact. Expect several. Do not name one root cause.>",
        "",
        "## What went well",
        "",
        "- <practice that shortened the incident>",
        "",
        "## What went poorly",
        "",
        "- <practice or gap that lengthened it>",
        "",
        "## Detection",
        "",
        "<Was the impact seen by an alert or by a customer? Record the gap for the observability review.>",
        "",
        "## Action items",
        "",
        "| # | Action | Owner | Due | Status |",
        "| --- | --- | --- | --- | --- |",
        "| 1 | <action that addresses a contributing factor> | <owner> | <YYYY-MM-DD> | open |",
        "",
        "Track each item to done. Re-check open items at the next review.",
    ]
    if warnings:
        out += ["", "## Warnings from the timeline check", ""] + [f"- {w}" for w in warnings]
    return "\n".join(out) + "\n"


def build(path: Path, phase: str, cadence: int) -> dict:
    """Validate and analyse the log.

    Returns a dict with keys: valid, problems, warnings, ordered (events), payload (JSON-ready),
    markdown (timeline). When valid is False, ordered, payload and markdown are empty.
    """
    events, problems, warnings = load_events(path)
    ordered = check(events, phase, problems, warnings) if events else []
    if problems:
        return {"valid": False, "problems": problems, "warnings": warnings,
                "ordered": [], "payload": {}, "markdown": ""}
    dur = durations(ordered)
    gaps = comms_gaps(ordered, cadence)
    payload = {
        "valid": True,
        "phase": phase,
        "cadence_minutes": cadence,
        "problems": [],
        "warnings": warnings,
        "durations": dur,
        "comms_gaps": gaps,
        "events": [
            {"ts": iso(e.ts), "kind": e.kind, "who": e.who, "text": e.text, "line": e.line} for e in ordered
        ],
    }
    markdown = render_timeline(ordered, phase, cadence, dur, gaps, warnings)
    return {"valid": True, "problems": [], "warnings": warnings,
            "ordered": ordered, "payload": payload, "markdown": markdown}


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate an incident event log (JSONL) and print a UTC timeline, durations and comms gaps."
    )
    parser.add_argument("events", help="path to the JSONL event log")
    parser.add_argument("--phase", choices=("open", "closed"), default="open",
                        help="open: incident still running (default). closed: all required kinds must be present.")
    parser.add_argument("--cadence", type=int, default=DEFAULT_CADENCE,
                        help=f"comms gap threshold in minutes (default {DEFAULT_CADENCE}); must be positive")
    parser.add_argument("--out", metavar="PATH", help="also write the result to PATH (only when the log is valid)")
    parser.add_argument("--json", action="store_true", help="print JSON instead of markdown")
    parser.add_argument("--postmortem", action="store_true",
                        help="print a postmortem skeleton prefilled with the timeline and durations")
    args = parser.parse_args(argv)

    if args.cadence <= 0:
        parser.error("--cadence must be a positive number of minutes")
    source = Path(args.events)
    if not source.is_file():
        parser.error(f"event log not found: {source}")
    out_path = Path(args.out) if args.out else None
    if out_path is not None and out_path.is_dir():
        parser.error(f"--out must be a file path, not a directory: {out_path}")

    try:
        result = build(source, args.phase, args.cadence)
    except UnicodeDecodeError:
        parser.error(f"event log is not UTF-8 text: {source}")
    except OSError as exc:
        print(f"error: could not read {source}: {exc}", file=sys.stderr)
        return 2

    if not result["valid"]:
        if args.json:
            print(json.dumps({"valid": False, "problems": result["problems"],
                              "warnings": result["warnings"]}, indent=2))
        else:
            for problem in result["problems"]:
                print(f"problem: {problem}", file=sys.stderr)
        return 1

    payload = result["payload"]
    if args.postmortem:
        text = render_postmortem(result["ordered"], args.phase, args.cadence, payload["durations"],
                                 payload["comms_gaps"], payload["warnings"])
    else:
        text = result["markdown"]
    rendered = json.dumps(payload, indent=2) + "\n" if args.json else text

    if out_path is not None:
        try:
            out_path.write_text(rendered, encoding="utf-8")
        except OSError as exc:
            print(f"error: could not write {out_path}: {exc}", file=sys.stderr)
            return 2
    sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    sys.exit(main())
