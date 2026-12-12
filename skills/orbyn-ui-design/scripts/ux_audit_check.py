#!/usr/bin/env python3
"""Check a documented, opt-in UX audit inventory without modifying its package."""
import argparse
import csv
import json
from pathlib import Path, PurePosixPath
import re
import sys

KEYS = ('flow', 'category', 'environment', 'state', 'input')
OUTCOMES = {'pass', 'finding', 'blocked', 'not_tested', 'not_applicable'}
STATUSES = {'open', 'resolved', 'deferred', 'rejected', 'duplicate'}
ID = re.compile(r'UX-[0-9]{3,}')
ID_IN_TEXT = re.compile(r'(?<![A-Za-z0-9-])UX-[0-9]{3,}(?![A-Za-z0-9-])')


def read_csv(path, required):
    with path.open(encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError(f'{path.name}: missing or duplicate columns')
        if set(required) - set(reader.fieldnames):
            raise ValueError(f'{path.name}: missing columns {sorted(set(required) - set(reader.fieldnames))}')
        rows = list(reader)
    if any(None in row for row in rows):
        raise ValueError(f'{path.name}: row has extra columns')
    return rows


def evidence_path(root, raw, errors, label):
    if not isinstance(raw, str) or not raw or '\\' in raw or ':' in raw:
        errors.append(f'{label}: invalid evidence path')
        return
    path = PurePosixPath(raw)
    if path.is_absolute() or '..' in path.parts or not path.parts:
        errors.append(f'{label}: evidence path must stay in package')
        return
    candidate = root.joinpath(*path.parts)
    try:
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(root)
        if not resolved.is_file():
            raise ValueError('not a file')
    except (OSError, RuntimeError, ValueError):
        errors.append(f'{label}: evidence missing, inaccessible, or outside package')


def key(row):
    return tuple((row.get(name) or '').strip() for name in KEYS)


def package_file(root, name):
    candidate = (root / name).resolve(strict=True)
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise ValueError(f'{name}: path escapes package') from exc
    if not candidate.is_file():
        raise ValueError(f'{name}: not a regular file')
    return candidate


def validate(root, plan, revision):
    root = root.resolve(strict=True)
    if not root.is_dir() or not revision.strip():
        raise ValueError('package must be a directory and revision must be non-empty')
    findings = json.loads(package_file(root, 'findings.json').read_text(encoding='utf-8'))
    if not isinstance(findings, list) or any(not isinstance(f, dict) for f in findings):
        raise ValueError('findings.json must be an array of objects')
    planned = read_csv(plan, KEYS)
    covered = read_csv(package_file(root, 'coverage.csv'), KEYS + ('outcome', 'reason', 'evidence'))
    queue = package_file(root, 'fix-queue.md').read_text(encoding='utf-8')
    # audit.md is required by the audit contract. Its prose has no fixed schema.
    package_file(root, 'audit.md').read_text(encoding='utf-8')
    errors = []
    if not planned:
        errors.append('planned coverage: no combinations')
    ids = {}
    valid_entries = []
    for index, finding in enumerate(findings, 1):
        label = f'finding {index}'
        fid = finding.get('id')
        if not isinstance(fid, str) or not ID.fullmatch(fid):
            errors.append(f'{label}: invalid id')
            continue
        if fid in ids:
            errors.append(f'{label}: duplicate id {fid}')
        else:
            ids[fid] = finding
        valid_entries.append((label, fid, finding))
        status = finding.get('status')
        if not isinstance(status, str) or status not in STATUSES:
            errors.append(f'{label} ({fid}): invalid status')
        if finding.get('revision') != revision:
            errors.append(f'{fid}: revision differs from expected revision')
        evidence = finding.get('evidence', [])
        if not isinstance(evidence, list):
            errors.append(f'{fid}: evidence must be an array')
        else:
            for item in evidence:
                evidence_path(root, item, errors, fid)
    for label, fid, finding in valid_entries:
        if finding.get('status') == 'duplicate':
            canonical = finding.get('duplicate_of')
            if not isinstance(canonical, str) or canonical not in ids or canonical == fid or ids[canonical].get('status') == 'duplicate':
                errors.append(f'{label} ({fid}): duplicate_of must name another non-duplicate finding')
    for fid in sorted(set(ID_IN_TEXT.findall(queue)) - ids.keys()):
        errors.append(f'fix-queue.md: unknown finding {fid}')
    expected = set()
    for row_num, row in enumerate(planned, 2):
        item = key(row)
        if not all(item):
            errors.append(f'planned coverage row {row_num}: blank combination')
            continue
        if item in expected:
            errors.append(f'planned coverage row {row_num} ({"/".join(item)}): duplicate combination')
        expected.add(item)
    observed = set()
    for row_num, row in enumerate(covered, 2):
        item = key(row)
        if not all(item):
            errors.append(f'coverage.csv row {row_num}: blank combination')
            continue
        if item in observed:
            errors.append(f'coverage.csv row {row_num} ({"/".join(item)}): duplicate combination')
        observed.add(item)
        outcome = (row.get('outcome') or '').strip()
        if outcome not in OUTCOMES:
            errors.append(f'coverage.csv row {row_num}: invalid outcome')
        references = [part.strip() for part in (row.get('finding_ids') or '').split(';') if part.strip()]
        if outcome == 'finding' and not references:
            errors.append(f'coverage.csv row {row_num}: finding outcome requires finding_ids')
        for fid in references:
            if fid not in ids:
                errors.append(f'coverage.csv row {row_num}: unknown finding {fid}')
        if outcome in {'blocked', 'not_tested', 'not_applicable'} and not (row.get('reason') or '').strip():
            errors.append(f'coverage.csv row {row_num}: outcome requires a reason')
        for path in (row.get('evidence') or '').split(';'):
            if path.strip():
                evidence_path(root, path.strip(), errors, f'coverage.csv row {row_num}')
    missing = expected - observed
    extra = observed - expected
    if missing:
        errors.append(f'coverage.csv: {len(missing)} planned combination(s) missing')
    if extra:
        errors.append(f'coverage.csv: {len(extra)} unplanned combination(s)')
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('package', type=Path)
    parser.add_argument('--plan', required=True, type=Path, help='CSV of planned coverage combinations')
    parser.add_argument('--revision', required=True, help='expected finding revision')
    args = parser.parse_args()
    try:
        errors = validate(args.package, args.plan, args.revision)
    except (OSError, RuntimeError, UnicodeError, ValueError, csv.Error, json.JSONDecodeError) as exc:
        print(f'Cannot validate audit package: {exc}', file=sys.stderr)
        return 2
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    print('Inventory checks passed. This does not establish audit completeness or validate evidence content.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
