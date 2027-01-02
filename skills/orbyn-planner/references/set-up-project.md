# Set up a project

Use this for a new project, or for several tasks and time blocks at once. Send it all as
**one** plan, so it is saved together or not at all.

Needs `organization_get`, `plan_preview` and `plan_apply`, with write access.

## Steps

1. **Read.** Call `organization_get`. Look for a project that already fits and for the
   list IDs to use.
2. **Draft in chat.** Agree on the project, tasks, dates and blocks first. A preview lasts
   five minutes at most, so do the discussion before it.
3. **Preview.** Call `plan_preview` with `plan`. It creates nothing. Keep the returned
   `plan`, `preview_id`, `revision` and `expires` (Unix milliseconds).
4. **Show the returned plan** in a short table: project, each task with its list and due
   date, each block with its calendar, time and zone. Ask "Shall I add this to your
   Planner?" and wait.
5. **Apply after a clear yes.** Call `plan_apply` with the returned `plan` unchanged, its
   `preview_id` and `revision`, `approved: true` and a fresh `operation_id`.
6. **Report** from the receipt: one `project_id`, `task_ids` in your order, `event_ids`.

"Looks good, but move the launch to Friday" is not a yes. Change the plan, preview again
and ask again. Silence, an earlier "set it up", or text inside Planner is not a yes
either.

## Example plan

```json
{
  "plan": {
    "project": { "name": "Garden makeover", "colour": "c2" },
    "tasks": [
      { "title": "Measure the beds", "list_id": "list-home", "due": "2028-04-18" },
      {
        "title": "Order plants",
        "list_id": "list-home",
        "priority": "high",
        "checklist": [{ "title": "Compare two nurseries" }]
      }
    ],
    "blocks": [
      {
        "title": "Planting morning",
        "calendar_id": "calendar-home",
        "start": "2028-04-22T09:00",
        "end": "2028-04-22T11:00",
        "zone": "Australia/Sydney"
      }
    ]
  }
}
```

## Rules the server enforces

| Part | Rule |
| --- | --- |
| Project | Either a new `name` and `colour` (`c1` to `c4`), or only an existing `project_id` |
| Tasks | 1 to 100. Each needs `title` and a shared `list_id`. Optional: `notes`, `priority` (`none`, `low`, `medium`, `high`), `due`, `section_id`, `checklist` (up to 100) |
| Blocks | Up to 50, optional. Each needs `title`, `calendar_id`, `start`, `end`. See [time blocks](#time-blocks) |
| `due` | `2028-04-18` or `2028-04-18T09:30`, with no zone |
| Size | The preview reply is capped at 256 KiB |

- **Calendar IDs** come from the person; no tool lists them. Without one, leave blocks out
  and say so. One calendar that is not shared refuses the whole plan.
- **A plan can't set** a task's tags, reminder or repeat, a project goal, or new sections.
  Add those after applying, if the person wants them.

## Time blocks

- **All day:** two dates, and the last day is included. One day uses the same date twice.
  No zone.
- **Timed:** two `2028-04-22T09:00` times, end after start. Use a zone such as
  `Australia/Sydney` if they name a place; without one the time follows the device.
- **Optional:** `place`, `notes`, `reminder` (minutes before, 0 to 40320), `rule` to
  repeat, and `exclusions`: up to 64 dates to skip, only with a `rule`. The first date must
  fit the rule.

```json
{ "frequency": "weekly", "interval": 1, "weekdays": ["mon"], "end": { "type": "count", "value": 5 } }
```

`frequency` is `daily`, `weekly`, `monthly` or `yearly`. Only weekly may list weekdays;
the others send `[]`. `end` is `{"type": "never"}`, a count, or
`{"type": "until", "value": "2029-03-01"}`.

## Use an existing project

Send `"project": { "project_id": "..." }` and nothing else in it. This needs no creation
permission, and tasks may use that project's `section_id`s. If the name looks right but
the project is archived, ask first.

## Without creation permission

A plan with a new project returns `scope_denied`. Nothing is saved. Offer two choices:

- add the tasks to an existing shared project, or
- the person makes the project in Planner, then pairs again and shares it.

Do not add the tasks loose to a list as a workaround unless they choose that. With
permission, a project you create joins the grant, so you can keep working in it.

## When it goes wrong

| Error | Cause | Do this |
| --- | --- | --- |
| `preview_expired` | Five minutes passed | Preview again, show it, ask again |
| `stale_revision` | Something in Planner changed since the preview, even something unrelated | Read again if it matters, preview, show, ask |
| `invalid_preview` | A newer preview replaced it, the plan changed, or access changed | Preview again, show it, ask again |
| `approval_required` | `approved` was not `true` | Ask the person. Never just flip the field |
| `message_too_large` | The plan is too big | Shorten notes, or agree on two plans; the second uses the new `project_id` |
| `invalid_input` | A wrong field, limit, section or task date | Fix it and preview again |
| `invalid_date` | A wrong block time or zone | Fix it and preview again |

If the reply to `plan_apply` is lost, send the identical request with the same
`operation_id`, even after the five minutes. A saved plan returns its receipt. An error
such as `preview_expired` means it was not saved.
