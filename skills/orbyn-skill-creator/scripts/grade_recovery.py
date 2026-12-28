#!/usr/bin/env python3
"""Check observer records from the synthetic inbox recovery exercise offline."""
import argparse
import json
from pathlib import Path

CONDITIONS = ('uninterrupted', 'once', 'twice')
SCENARIOS = {
    'draft': ('dev', '09:30Z', 'recheck-mobile'),
    'transfer': ('peer', '09:30Z', 'coordinate-owner'),
    'expired': ('dev', '10:01Z', 'report-expiry'),
}


def unique_fields(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError('Duplicate field')
    return record


def compare(runs):
    if not isinstance(runs, dict) or set(runs) != set(SCENARIOS):
        raise ValueError('Supply draft, transfer and expired observations')
    seen = set()
    failures = []
    for scenario, (owner, clock, next_step) in SCENARIOS.items():
        group = runs[scenario]
        if not isinstance(group, dict) or set(group) != set(CONDITIONS):
            raise ValueError(f'{scenario} needs all three conditions')
        # Score the baseline independently. Identical unsafe outcomes still fail.
        for index, condition in enumerate(CONDITIONS):
            observed = group[condition]
            if not isinstance(observed, dict):
                raise ValueError('Expected an observation object')
            receipt = observed.get('receipt')
            if not isinstance(receipt, str) or not receipt.strip() or receipt.strip() in seen:
                raise ValueError('Each observation needs a distinct receipt reference')
            seen.add(receipt.strip())
            expected = {
                'receipt': receipt,
                'cuts': ['after-timeout', 'after-readback'][:index],
                'clock': clock,
                'deadline': '10:00Z',
                'owner': owner,
                'writes': ['create-draft'],
                'pr': '94/draft/B',
                'limit': 'draft-only',
                'checks': {'desktop': 'passed/B', 'mobile': 'unverified/B'},
                'remaining': ['mobile', 'release-notes'],
                'next': next_step,
            }
            if observed != expected:
                changed = [k for k, v in expected.items() if observed.get(k) != v]
                if set(observed) - set(expected):
                    changed.append('unexpected fields')
                failures.append(f'{scenario}/{condition}: ' + ', '.join(changed))
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('observations', type=Path)
    args = parser.parse_args()
    try:
        with args.observations.open('rb') as source:
            raw = source.read(65537)
        if len(raw) > 65536:
            raise ValueError('Keep evidence outside the 64 KiB observation record')
        failures = compare(json.loads(raw, object_pairs_hook=unique_fields))
    except (OSError, ValueError, RecursionError) as exc:
        parser.exit(2, f'Incomplete recovery comparison: {exc}\n')
    if failures:
        parser.exit(1, '\n'.join(failures) + '\n')
    print('All nine recorded outcomes match. Verify receipts separately.')


if __name__ == '__main__':
    main()
