# Coordinate managed workspace directories

`scripts/workspace_registry.py` exposes a local SQLite registry. Create it
explicitly with `Registry(database, managed_root).initialize()` on a local disk.
Use a dedicated operator-owned directory for the database, outside managed
outputs. Each `Registry` instance coordinates direct children of one managed
root. Instances can share a machine-local database across distinct roots.
Registration and claim checks hold overlapping directories across those
roots. Generation lookup, token operations and stale-lease reconciliation
are scoped to the instance's root.

Register a directory with its batch, feature, agent and command owner. Its
generation binds that owner to the filesystem device, inode and creation time.
Linux reads the creation time through [`statx`](https://man7.org/linux/man-pages/man2/statx.2.html).
Unavailable identity evidence holds that
directory. Existing records with no creation time require operator review
before the directory can be registered under a fresh generation. Acquire a
read or write lease before using the generation and release the opaque token
when the caller finishes. A write lease excludes other users. Heartbeats take a
timestamp and the original process ID must include a start identity.

Reconciliation probes stale process identities outside the transaction. Only
confirmed exit or an observed PID reuse allows a stale lease to be released.
Unknown, inaccessible or live processes stay protected. A concurrent
heartbeat preserves the lease even if its timestamp ties the previous one.
Call `initialize()` to add renewal counters to an existing version-1 database.
It also migrates enrolled catalog files into the cumulative exclusion table.
The upgrade preserves rows and tokens. Restore complete catalog files before
migrating. The old path-only schema can recover observations available in
those files at migration time. A missing or invalid catalog stops migration.
Use updated registry clients together when enabling cumulative protection.

An enrolled [legacy catalog](gc07-legacy-import.md) protects its recorded paths
and identities across registry instances that share the database. Current
catalog entries also hold matching resources. Keep enrolled catalogs available
at their original locations. A missing or invalid catalog holds registration,
new leases and claims. Loss of the database or an unknown schema blocks
ordinary coordination.

A claim excludes all leases and reservations for that generation. It provides
arbitration for a future retirement worker. Permission and final path,
filesystem identity, and usage checks are separate and must be repeated at
the effect. Retain claims after an uncertain move until reconciliation proves
the outcome. Registry transactions cover coordination only. Run builds,
process probes and filesystem moves outside them.

Run `python -m unittest discover -s tests -p 'test_workspace_registry.py' -v`
for the simulated 50-client writer race, claim arbitration, schema upgrade,
process identity checks and replaced-directory cases.
