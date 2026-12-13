# Stage workspace runtime updates

`scripts/workspace_rollout.py` exposes a scheduler-driven state machine. Supply
ordered host groups, a retry interval and a driver for compatible preferences,
activation, health observations and verified rollback. Serialize events for
each rollout. Persist `checkpoint()` after accepting an offer, and pass an
atomic checkpoint writer as `persist` to `tick` and `replace_critical`. The
state machine checkpoints before activation and rollback effects, then saves
the result. Use `Rollout.from_checkpoint` on restart so attempts and retry
deadlines continue from the saved state. Keep host identifiers and scheduler
configuration with the operator.

An in-progress candidate stays fixed. New offers consolidate into the most
recent revision at the highest pending risk. Each stage requires synthetic checks
and passing workload evidence whenever that evidence is available. Documentation
has no observation delay, helper changes require 24 hours, and runtime or
unclassified changes require 48 hours. A reported outage interrupts the
observation window and starts a new window when health checks resume. Replayed
offers for the last completed revision are idempotent.

The scheduler supplies timezone-aware times. When a host goes offline it gets
three scheduled retries, then the rollout is held. An incompatible preferences
schema holds the rollout before changing that host. Failed activation or health
checks trigger rollback and report if rollback could not be verified. An
owner-authorized critical replacement also requires successful rollback of
the hosts already changed by the current candidate. An offline response during
activation triggers another activation attempt because the first may have lost
its acknowledgement. Use `rollback_activated` to retry recovery for a held
rollout, then persist the result. Recovery leaves the rollout held.

The supplied `LocalDriver` stages a reviewed revision into a local store and
asks that revision to preview the existing preferences before activation. It
requires the [GC-03 preferences](gc03-preferences.md) opt-in and records their
digest with the prior active and fallback revisions for that attempt.
`LocalTarget` resolves relative preference paths against the caller's working
directory when it is configured. Activation and health checks re-read those
preferences. Rollback restores the previous active revision and any verified
previous fallback. Existing tasks keep their [launcher pins](gc02-runtime.md).
Legacy receipts can recover a missing fallback field before activation if the
previous selection is still active. Once activation has overwritten a fallback
absent from the receipt, rollback uses only the verified state it can establish.
Preferences stay on the host. The controller supplies connectivity,
workload checks, retry scheduling and any authentic critical-replacement
authorization.

Run `python -m unittest discover -s tests -p 'test_workspace_rollout.py' -v`.
Tests use a simulated scheduler clock, disposable runtime stores and an
unapproved critical-replacement request. The library supplies an adapter
interface for the operator's existing scheduler.
