# Observe retirement decisions in shadow mode

`workspace_shadow.proposals` opens the GC-05 registry read-only and checks
identities for one bounded page under its managed root. Pass the last
generation as `after` to read the next page. Proposals use the same cumulative
and current catalog exclusions as registry leases and claims. Shadow reads
leave the catalog and database untouched. Use `compare` with the legacy
report-only eligibility callback. Explicit legacy denials and unknown
results are counted separately. An unavailable legacy probe counts as unknown.

`sample_page` records elapsed time for the indexed scan, the bounded legacy
comparison and an optional read-only pickup. The comparison time includes any
work the legacy callback performs. Results default to simulated evidence.

Use a `Pilot` for one revision and a selected host roster. Record observations
from the host runner using measured scan latency, comparison counts and
resumption cost where exercised. Supply trustworthy timestamps and label
observed evidence only after an actual host measurement. Save each observation
with `Pilot.save` and resume with
`Pilot.load` using the same revision and roster. Use one writer per pilot
checkpoint and keep the evidence and report in operator-owned storage.
Simulation timing appears in a separate `simulation` summary. A host with
simulated entries stays held.

Each host needs seven elapsed days of observed comparisons, with gaps of at
most one day and at least one measured resumption in that window. Idle scans
carry timing data and contribute zero comparison coverage. Unsafe, unknown and
future-dated observations hold that host. Reports bind the revision, host
decisions and measurements to a digest consumed by the
[GC-09 approval gate](gc09-retirement-gate.md).

## Summarize evidence and build pressure

For a read-only review, supply the saved checkpoint, its exact revision and its
ordered host roster to `workspace_pilot_summary.py`. The optional private
budget JSON maps each host to a list of GC-10 `BuildBudget.pressure(generation)`
results collected on that host. Collect one reading per volume, since each
reading already includes that volume's reservations and queue.

```sh
python scripts/workspace_pilot_summary.py --checkpoint <pilot.json> --revision <revision> --host <first-host> --host <second-host> --budget-pressure <pressure.json>
```

The summary prints an unchanged `shadow_report` and separate `budget_pressure`
lists. An empty list means no pressure reading was supplied for that host.
`null` free bytes means the physical measurement was unavailable. Pressure
provides context for review and carries no recovered-space estimate. The
embedded `shadow_report` retains the GC-08 digest and host evidence decisions
used by [GC-09](gc09-retirement-gate.md). GC-09 independently checks owner
authorization and live conditions before retirement.

Run `python -m unittest discover -s tests -p 'test_workspace_shadow.py' -v` to
exercise the windows on a simulated clock and the read-only index on disposable
fixtures.

In one Windows sample using the GC-01 one-agent fixture, the index scan took
2.6 ms, the comparison took 1.68 s including the legacy report, and pickup took
101 ms. The legacy report held the single proposed candidate. This sample
uses simulated provenance and contributes zero observed coverage.
