# Save a recoverable checkpoint

For long, redirected or transferable work, update the existing
[structured handoff](handoffs.md) as part of the task. Keep short, obvious
changes lightweight. The agent handles this without asking the user to log
progress. Use a private, stable task ID scoped to the project and deliverable.

| Event | What to capture |
| --- | --- |
| steering, decision | Latest direction, exclusions, superseded assumptions and affected checks |
| milestone, failure | Actual revision, completed work, failed attempts, evidence pointers and next step |
| action-start | Intended effect, target and revision, how to find its result if interrupted |
| action-result | Confirmed outcome and receipt after readback |
| ownership, pause, transfer | Active writer, remaining work, deadline, pending effects and blockers |
| precompact | Refresh the same record when context runs low or a host signals compaction |

Save at these transitions even without a context meter or callback. Before an
external action, keep the intended effect, target and revision in the structured
next action when available. Put readback instructions in the task record.
An action-start event
means the outcome is unknown until verified. Save before dispatch and again
after observing the result. If unsure, save a failure and leave the start open.
If saving fails, preserve current work and repair the checkpoint before
a dependent operation. Continue independent safe work. If a response is lost,
inspect the target before retrying, including after several later checkpoints.
Keep unresolved effects visible until reconciled.

## Use the local store

Choose a new child directory under a trusted, private local parent outside
tracked files and shared sync folders. Use owner-only permissions (0700 on
POSIX, private inherited ACLs on Windows). Keep every input and export private.
Store only reviewed handoff data, never credentials, raw transcripts, other
people's private content or sensitive tool output. The helper does no redaction.
Use one store per task on a local filesystem with SQLite locking.

From the workflow skill directory, substitute project-approved paths for the
variables. The first save expects generation zero. Subsequent saves use the
generation whose record you actually reconciled. The input is a validated
UTF-8 handoff up to 64 KiB. A task ID in the handoff must match the store.

```sh
python3 scripts/checkpoint.py --store "$store" --task demo-82 save milestone "$handoff" --expected 0
python3 scripts/checkpoint.py --store "$store" --task demo-82 status
python3 scripts/checkpoint.py --store "$store" --task demo-82 read
```

Save commits a complete snapshot in one transaction. A competing writer with
the same expected generation must reload and reconcile. Never retry by simply
incrementing the number. Storage generation counts saves independently of user
corrections. Status reports generation, event and pending start. Read returns
the original handoff on standard output, with no
wrapper. Redirect only into a new private file. Use `read --previous` for
diagnosis. The last two commits and any unresolved action start are retained.

Only one external effect can be outstanding per store. When status shows
`pending_start`, inspect `read --pending` privately and check the original
target. Once the outcome is confirmed, save `action-result` with
`--started N` matching that start generation as well as `--expected` matching
the latest checkpoint. The helper checks identity, not the truth of a receipt.
Advance a structured contract generation when changing its scope.
Never silently roll back to an
older instruction or treat a saved record as permission. An expired deadline
blocks normal validation. Report it and use the original task record to
reconcile any authorized extension.

## Host integration

A trusted adapter can call the same save command with `precompact` and its
last observed generation before a host replaces history. Wait for success
before voluntarily compacting. A forced interruption may skip the event.
On resume run `status`, read the latest handoff and confirm status is unchanged.
If the generation advanced, reconcile the newer record. Then follow
[session pickup](../playbooks/session-pickup.md). Reconcile the latest user
instructions, actual Git state, owner and pending actions before acting.
No hooks are installed. If Python or SQLite is unavailable, use the same
events with the project's private record and one designated writer.
