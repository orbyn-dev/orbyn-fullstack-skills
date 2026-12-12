#!/usr/bin/env python3
"""Record change outcomes and report how often review caught real defects.

`add` reads the JSON-array ledger at `--ledger`, validates one outcome entry and
atomically rewrites the array. `report` reads the same file and prints counts by
signal and review, the catch rate with its denominator, the unknown and
safe-blocked counts and per-path counts; `--json` prints that report as JSON.
The helper reads and writes only the given ledger. It runs no network or shell
commands and uses the standard library only.
"""
import argparse
import datetime
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unicodedata

SIGNALS = ('incident', 'revert', 'fix-forward', 'canary-block', 'public-issue', 'safe-blocked')
REVIEWS = ('caught', 'missed', 'unknown')
MIN_DECIDED = 5
SHA = re.compile(r'[0-9a-fA-F]{7,40}\Z')
DATE = re.compile(r'\d{4}-\d{2}-\d{2}\Z')
REQUIRED = ('change', 'signal', 'impact', 'path', 'review', 'date')
OPTIONAL = ('gate', 'evidence', 'notes')


def check_sha(value):
    if not isinstance(value, str) or not SHA.fullmatch(value):
        raise ValueError(f'invalid change SHA {value!r}: expected 7 to 40 hexadecimal characters')
    return value


def check_date(value):
    if not isinstance(value, str) or not DATE.fullmatch(value):
        raise ValueError(f'invalid date {value!r}: expected YYYY-MM-DD')
    try:
        datetime.date.fromisoformat(value)
    except ValueError as error:
        raise ValueError(f'invalid date {value!r}: {error}') from error
    return value


def same_change(first, second):
    first, second = first.lower(), second.lower()
    return first.startswith(second) or second.startswith(first)


def has_control(value):
    return any(unicodedata.category(char) in ('Cc', 'Zl', 'Zp') for char in value)


def check_entry(entry, where):
    if not isinstance(entry, dict):
        raise ValueError(f'{where}: entry must be a JSON object')
    missing = [name for name in REQUIRED if name not in entry]
    if missing:
        raise ValueError(f'{where}: missing {", ".join(missing)}')
    try:
        check_sha(entry['change'])
        check_date(entry['date'])
    except ValueError as error:
        raise ValueError(f'{where}: {error}') from error
    if entry['signal'] not in SIGNALS:
        raise ValueError(f'{where}: invalid signal {entry["signal"]!r}')
    if entry['review'] not in REVIEWS:
        raise ValueError(f'{where}: invalid review {entry["review"]!r}')
    for name in ('impact', 'path'):
        if not isinstance(entry[name], str) or not entry[name].strip():
            raise ValueError(f'{where}: {name} must be a non-empty string')
        if has_control(entry[name]):
            raise ValueError(f'{where}: {name} must not contain control characters or line separators')
    for name in OPTIONAL:
        if name in entry:
            if not isinstance(entry[name], str):
                raise ValueError(f'{where}: {name} must be a string')
            if has_control(entry[name]):
                raise ValueError(f'{where}: {name} must not contain control characters or line separators')


def read_ledger(ledger):
    if not ledger.exists():
        return []
    try:
        text = ledger.read_text(encoding='utf-8')
    except OSError as error:
        raise ValueError(f'cannot read {ledger}: {error}') from error
    try:
        entries = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError(f'{ledger}: not JSON: {error}') from error
    if not isinstance(entries, list):
        raise ValueError(f'{ledger}: ledger must be a JSON array')
    for number, entry in enumerate(entries, 1):
        check_entry(entry, f'{ledger}: entry {number}')
    for first in range(len(entries)):
        for second in range(first + 1, len(entries)):
            if same_change(entries[first]['change'], entries[second]['change']):
                raise ValueError(
                    f'{ledger}: entries {first + 1} and {second + 1} name the same change; '
                    'keep one row per causing change')
    return entries


def write_ledger(ledger, entries):
    """Replace the whole file through a sibling temp file; a failure leaves the old file."""
    ledger.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix=f'.{ledger.name}.', suffix='.tmp', dir=str(ledger.parent))
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, 'w', encoding='utf-8') as handle:
            json.dump(entries, handle, indent=2)
            handle.write('\n')
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, ledger)
    except BaseException:
        try:
            temporary.unlink()
        except OSError:
            pass
        raise


def build_entry(args):
    impact = args.impact.strip()
    path = args.path.strip()
    if not impact:
        raise ValueError('--impact must not be empty')
    if not path:
        raise ValueError('--path must not be empty')
    return {
        'change': check_sha(args.change),
        'signal': args.signal,
        'impact': impact,
        'path': path,
        'review': args.review,
        'gate': (args.gate or '').strip(),
        'evidence': (args.evidence or '').strip(),
        'date': check_date(args.date or datetime.date.today().isoformat()),
        'notes': (args.notes or '').strip(),
    }


def report_metrics(entries):
    counts_by_signal = {name: 0 for name in SIGNALS}
    counts_by_review = {name: 0 for name in REVIEWS}
    per_path = {}
    for entry in entries:
        counts_by_signal[entry['signal']] += 1
        counts_by_review[entry['review']] += 1
        per_path[entry['path']] = per_path.get(entry['path'], 0) + 1
    decided_rows = [entry for entry in entries if entry['signal'] != 'safe-blocked']
    caught = sum(entry['review'] == 'caught' for entry in decided_rows)
    missed = sum(entry['review'] == 'missed' for entry in decided_rows)
    decided = caught + missed
    needed = max(0, MIN_DECIDED - decided)
    return {
        'entries': len(entries),
        'counts_by_signal': counts_by_signal,
        'counts_by_review': counts_by_review,
        'caught': caught,
        'missed': missed,
        'decided': decided,
        'catch_rate': round(caught / decided, 4) if decided else None,
        'unknown': counts_by_review['unknown'],
        'safe_blocked': counts_by_signal['safe-blocked'],
        'status': 'insufficient-data' if decided < MIN_DECIDED else 'ok',
        'needed': needed,
        'per_path': per_path,
    }


def show_report(report):
    lines = [f"entries: {report['entries']}"]
    lines.append('signals: ' + '  '.join(f"{name}={report['counts_by_signal'][name]}" for name in SIGNALS))
    lines.append('review: ' + '  '.join(f"{name}={report['counts_by_review'][name]}" for name in REVIEWS))
    if report['status'] == 'insufficient-data':
        noun = 'outcome' if report['needed'] == 1 else 'outcomes'
        lines.append(f"catch rate: insufficient-data ({report['caught']} caught / "
                     f"{report['decided']} decided; {report['needed']} more decided {noun} needed)")
    else:
        lines.append(f"catch rate: {report['catch_rate']:.1%} "
                     f"({report['caught']} caught / {report['decided']} decided)")
    lines.append(f"unknown: {report['unknown']}")
    lines.append(f"safe-blocked: {report['safe_blocked']}")
    if report['per_path']:
        lines.append('paths:')
        lines.extend(f'  {path}: {count}' for path, count in sorted(report['per_path'].items()))
    else:
        lines.append('paths: (none)')
    return '\n'.join(lines)


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest='command', required=True)
    record = commands.add_parser('add', help='append one validated outcome')
    record.add_argument('--ledger', type=Path, required=True, help='JSON-array ledger path')
    record.add_argument('--change', required=True, help='causing change SHA (7 to 40 hex)')
    record.add_argument('--signal', choices=SIGNALS, required=True)
    record.add_argument('--impact', required=True, help='short user or system impact')
    record.add_argument('--path', required=True, help='causing path or area')
    record.add_argument('--review', choices=REVIEWS, required=True,
                        help='caught: the replayed gate flags the defect; missed: it does not; '
                             'unknown: no replay evidence')
    record.add_argument('--gate', help='review gate or check that should have caught it')
    record.add_argument('--evidence', help='link or identifier for the outcome')
    record.add_argument('--date', help='YYYY-MM-DD (default: today)')
    record.add_argument('--notes', help='optional short note')
    summary = commands.add_parser('report', help='show counts and the review catch rate')
    summary.add_argument('--ledger', type=Path, required=True, help='JSON-array ledger path')
    summary.add_argument('--json', action='store_true')
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == 'add':
        try:
            entry = build_entry(args)
            check_entry(entry, 'new entry')
        except ValueError as error:
            parser.error(str(error))
        try:
            entries = read_ledger(args.ledger)
            for number, row in enumerate(entries, 1):
                if same_change(entry['change'], row['change']):
                    raise ValueError(
                        f'new entry and entry {number} name the same change; '
                        'keep one row per causing change')
            entries.append(entry)
            write_ledger(args.ledger, entries)
        except (OSError, ValueError) as error:
            print(f'outcome_ledger: {error}', file=sys.stderr)
            return 1
        print(f'Recorded in {args.ledger}')
        return 0
    try:
        report = report_metrics(read_ledger(args.ledger))
    except (OSError, ValueError) as error:
        print(f'outcome_ledger: {error}', file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2, sort_keys=True) if args.json else show_report(report))
    return 0


if __name__ == '__main__':
    sys.exit(main())
