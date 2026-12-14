# Budget storage for parallel builds

Initialize `BuildBudget` against the [GC-05 registry](gc05-registry.md). Call
`admit` with a stable request ID, registered generation, unwritten-byte
estimate and free-space floor. Use the same inputs on retry. A reserved
request has capacity for its estimate. Acquire the matching reader or writer
lease through [GC-06](gc06-build-resumption.md) before using the output.
Serialize launch and cancellation for each request in the controller.

Write requests wait in first-in, first-out order on each volume. Admission uses
measured physical free space, outstanding unwritten reservations and the highest
floor among the new request and active requests on that volume. An unavailable
disk reading queues writes. Queued requests protect their generation from
retirement without committing write capacity. For confirmed read-only warm reuse,
request zero unwritten bytes and a zero floor to proceed alongside queued writes.

Use the budget as the reservation owner for an enrolled generation. Existing
registry reservations on other generations count toward volume pressure.
Call `reconcile` to lower the remaining estimate after observing its writes in
physical usage. Call `finish` after a build exits or a queued request is
cancelled. After interruption, keep the reservation until the controller
confirms the write obligation ended. An active writer keeps its reservation.
`pressure` reports physical free bytes,
outstanding reservations, the active floor and queued demand. Only a fresh
physical reading can credit space after recycling.

Use `retention_order` with the [GC-09 approval gate](gc09-retirement-gate.md)
and current eligibility checks. Warm artifacts, pinned previews and entries
with uncertain eligibility stay protected. The remaining candidates sort by
expected rebuild seconds per allocated byte. `rank_candidates` also supplies
read-only ordering for shadow reports. Send any retirement action through
GC-09 with a `retention_candidate(path)` callback that reads current warm and
preview-pin metadata. The gate checks that metadata again at the platform's
final move boundary. The policy compares warm deadlines by their UTC instant.

## Compare with GC-01

```sh
python scripts/gc10_benchmark.py --runs 7
python -m unittest discover -s tests -p 'test_workspace_budget.py' -v
```

The paired benchmark alternates the order of both arms and runs the same
[GC-01](gc01-baseline.md) one-agent pickup and warm artifact read in each.
The candidate adds budget admission and a reader lease. JSON output includes
raw samples, total Python-process CPU across the pairs and median elapsed
resume time, which includes Git waits.

In seven local Windows pairs, total process CPU was 62.5 ms for the baseline and
172 ms for the candidate. Median elapsed resume time was 74 ms and 93 ms,
respectively. These measurements describe bookkeeping overhead on the fixture.
Process-tree CPU and Rust or Node.js warm-build savings require an equivalent
workload with child-process instrumentation in both arms.
