#!/usr/bin/env python3
"""Compare GC-01 pickup with and without warm build budget and lease bookkeeping."""
import argparse
import json
import os
from statistics import median
import time

from gc01_benchmark import measure, pickup
from gc01_fixture import workspace_fixture
from workspace_budget import BuildBudget, compare_measurements
from workspace_registry import Owner, Process, Registry


WORKLOAD = 'GC-01 one-agent pickup and one warm artifact read'
SCOPE = 'Total Python process CPU and median elapsed wall time including Git waits'


def run(runs):
    raw = {'baseline': [], 'candidate': []}
    with workspace_fixture(1) as fixture:
        managed = fixture.root.parent / 'managed'
        output = managed / 'build'
        output.mkdir(parents=True)
        payload = (fixture.shared_cache / 'shared.bin').read_bytes()
        artifact = output / 'shared.bin'
        artifact.write_bytes(payload)
        registry = Registry(fixture.root.parent / 'registry.sqlite', managed)
        registry.initialize()
        generation = registry.register(output, Owner('fixture', 'feature', 'agent', 'warm-read'))
        budget = BuildBudget(registry)
        budget.initialize()
        process = Process(os.getpid(), str(time.time_ns()))

        def baseline():
            pickup(fixture)
            return artifact.read_bytes()

        def candidate(request):
            if budget.admit(request, generation, 0, 0) != 'reserved':
                raise RuntimeError('Warm fixture could not obtain a build budget')
            try:
                token = registry.acquire(generation, 'read', process, time.time())
                try:
                    return baseline()
                finally:
                    registry.release(token)
            finally:
                budget.finish(request)

        for index in range(runs):
            pair = [('baseline', baseline), ('candidate', lambda request=f'warm-{index}': candidate(request))]
            for arm, operation in pair if index % 2 == 0 else reversed(pair):
                result, metrics = measure(operation)
                if result != payload:
                    raise RuntimeError(f'{arm} did not read the expected fixture artifact')
                raw[arm].append(metrics)

    summary = {
        arm: {
            'workload': WORKLOAD,
            'measurement_scope': SCOPE,
            'compute_seconds': sum(row['python_process_cpu_seconds'] for row in samples),
            'resume_seconds': median(row['elapsed_wall_seconds'] for row in samples),
        }
        for arm, samples in raw.items()
    }
    return {**summary, 'paired_runs': runs,
            'candidate_minus_baseline': compare_measurements(summary['baseline'], summary['candidate']),
            'raw_samples': raw}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runs', type=int, default=7)
    args = parser.parse_args(argv)
    if args.runs < 1:
        parser.error('--runs must be positive')
    print(json.dumps(run(args.runs), indent=2))


if __name__ == '__main__':
    main()
