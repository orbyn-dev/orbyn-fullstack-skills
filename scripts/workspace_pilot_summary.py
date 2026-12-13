#!/usr/bin/env python3
"""Combine shadow readiness and host-supplied budget pressure for read-only review."""

import argparse
from datetime import UTC, datetime
import json
from pathlib import Path
import sys

from workspace_runtime import read_json
from workspace_shadow import Pilot


PRESSURE_COUNTS = ('unwritten_reserved_bytes', 'reserve_floor_bytes', 'queued_builds',
                   'queued_write_estimate_bytes')
PRESSURE_BYTES_OR_UNKNOWN = ('physical_free_bytes', 'unreserved_bytes')
PRESSURE_FIELDS = ('volume', *PRESSURE_COUNTS, *PRESSURE_BYTES_OR_UNKNOWN)


def pressure_reading(reading):
    if not isinstance(reading, dict) or not all(field in reading for field in PRESSURE_FIELDS):
        raise ValueError('Incomplete budget pressure reading')
    volume = reading['volume']
    if not isinstance(volume, str) or not volume.strip():
        raise ValueError('Budget pressure requires a volume identifier')
    required = [reading[key] for key in PRESSURE_COUNTS]
    optional = [reading[key] for key in PRESSURE_BYTES_OR_UNKNOWN if reading[key] is not None]
    if any(type(value) is not int or value < 0 for value in (*required, *optional)):
        raise ValueError('Budget pressure contains an invalid byte or count value')
    free = reading['physical_free_bytes']
    expected = None if free is None else max(0, free - reading['unwritten_reserved_bytes'])
    if reading['unreserved_bytes'] != expected:
        raise ValueError('Budget pressure has inconsistent free space values')
    return {key: reading[key] for key in PRESSURE_FIELDS}


def summarize(pilot, now, budget_pressure):
    """Preserve the GC-08 report and attach independent GC-10 volume snapshots."""
    if not isinstance(budget_pressure, dict) or budget_pressure.keys() - set(pilot.hosts):
        raise ValueError('Budget pressure must be keyed by selected pilot hosts')
    report = pilot.report(now)
    by_host = {}
    for host in report['hosts']:
        rows = budget_pressure.get(host, [])
        if not isinstance(rows, list):
            raise ValueError(f'Expected a list of budget pressure readings for {host}')
        volumes = {}
        for row in rows:
            reading = pressure_reading(row)
            volume = reading['volume']
            if volume in volumes:
                raise ValueError(f'Duplicate volume in budget pressure for {host}: {volume}')
            volumes[volume] = reading
        by_host[host] = [volumes[volume] for volume in sorted(volumes)]
    return {'schema_version': 1, 'shadow_report': report, 'budget_pressure': by_host}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checkpoint', type=Path, required=True, help='Private GC-08 pilot checkpoint')
    parser.add_argument('--revision', required=True)
    parser.add_argument('--host', action='append', required=True, help='Selected host from the checkpoint roster')
    parser.add_argument('--budget-pressure', type=Path, help='Optional JSON mapping hosts to volume readings')
    args = parser.parse_args(argv)
    try:
        pilot = Pilot.load(args.checkpoint, revision=args.revision, hosts=args.host)
        pressure = read_json(args.budget_pressure.absolute()) if args.budget_pressure else {}
        result = summarize(pilot, datetime.now(UTC), pressure)
    except (OSError, ValueError) as error:
        print(f'Pilot summary: {error}', file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
