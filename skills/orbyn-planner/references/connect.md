# Connect to Planner

Use this to check access, or when a call fails on access. Your part is to read the
error and explain the next step. The person does the pairing.

## Check the connection

1. Confirm the session offers tools starting with `orbyn_planner_`. If there are none,
   the server is not set up in this host. Say so and stop; the person adds it using
   their Planner version's own connector guide.
2. Call `organization_get` with no arguments. A reply means Planner is open and the
   grant works. It returns:

   | Field | Holds |
   | --- | --- |
   | `revision` | The value your next write needs |
   | `lists` | `list_id`, name, colour |
   | `projects` | `project_id`, name, colour, goal, archived, ordered sections |
   | `tags` | `tag_id`, name, colour |

3. Tell the person in one line what is shared, such as "I can see two lists and one
   project."

## What you can't see

The reply shows only what was shared. No tool reports these, so ask when they matter:

- **Read or write access, and permission to create.** Don't send a trial write to find
  out. The first real change shows it.
- **Calendars.** No tool lists calendars, or the events in them. The person must give you
  the calendar ID, and it must be one they shared when pairing.
- **When the grant ends.** It lasts 24 hours from pairing.

Something missing from a reply may exist but not be shared. Say "I can't see it", not
"it doesn't exist".

## Pairing belongs to the person

They run the connector program themselves, in their own terminal, with the single word
`pair`. It asks for the account ID or `device`, list IDs, optional calendar, project and
tag IDs, `read` or `write`, and for write access, whether new lists and projects may be
created. They type `PAIR` to confirm. Suggest the smallest access that fits the task,
and leave every answer to them.

A new pairing needs `revoke` first, even after the old one expired. Otherwise it stops
with `revoke_first`. Pairing also cancels any waiting plan preview.

## What an error means

| Error | Plain meaning | What the person does |
| --- | --- | --- |
| `planner_unavailable`, `unavailable` | Planner is closed, still loading or busy | Opens Planner, waits for it to load, answers any prompt |
| `grant_expired` | The 24 hours are over | Runs `revoke`, then `pair` |
| `grant_revoked` | No valid pairing: never paired, revoked, replaced, or the account or its sign-in changed | Opens the right account. If it still fails, runs `revoke`, then `pair` |
| `wrong_profile` | Planner has a different account open from the paired one | Switches account in Planner, or pairs again for this one |
| `scope_denied` | This item or action was not shared | See below |
| `unsupported_version` | Planner and the connector are different versions | Installs matching versions |
| `vault_unavailable`, `invalid_grant` | The system's password store is locked, or its saved pairing can't be read | Unlocks it. If that fails, runs `revoke`, then `pair` |

Retry a read once after they say it is fixed. Do not loop. If a write was in flight,
retry that identical request first. After a new pairing an old receipt can't be
replayed, so read the item to see whether the change was saved.

## Working out `scope_denied`

- **Reads work and every change fails:** the grant is probably read-only. Carry on with
  reading and list the changes for the person to make. `plan_preview` also needs write
  access, although it creates nothing.
- **Only creating a list or project fails:** there is no creation permission. Offer an
  existing one.
- **One task fails:** it may be in a project that was not shared, or carry a tag that was
  not shared. `task_get` hides both, so say "probably".
- **Events fail:** the calendar was not shared, or is a subscribed one that can't be
  changed.
- **Renaming the Inbox fails:** it is protected.

Only a new pairing widens access. Say what is missing and let the person decide.
