# Daily work

Use this to find, finish, move or edit tasks, and for reminders, repeats, checklists and
events. Writes follow the revision and UUID rules in [the main page](../SKILL.md#method).

## Find a task

`task_search` takes any of `query` (part of a title), `date` (due that day), `done`,
`list_id`, `project_id`, `tag_id`, `priority` and `limit` (1 to 100, normally 25). It
returns ID, title, list, done and due.

- It searches titles only, not notes.
- It does not say when results were cut off. If you get as many as `limit`, narrow the
  search or say there may be more.
- There is no overdue filter. Search `done: false` and compare `due` with today.

Use `task_get` only when you need notes, steps, tags or the repeat rule.

## Change a task

| Want | Tool and key arguments |
| --- | --- |
| Add one | `task_create`: `operation_id`, `list_id`, `title`; optional `notes`, `priority`, `due`, `reminder`, `checklist`. Takes no `revision`, project or tags |
| Finish or reopen | `task_complete`: `done` true or false. Asking for the state it already has returns `invalid_input` |
| Reschedule | `task_edit` with `changes: {"due": "2028-04-20"}`; `null` clears it |
| Edit | `task_edit` with `changes`: `title`, `notes`, `priority`, `list_id`, `placement`, `tags` |
| Put in a project | `placement: {"project_id": "...", "section_id": "..."}`; `null` takes it out |
| Copy | `task_duplicate`: `task_id`, destination `list_id` |
| Trash or bring back | `task_trash`, `task_restore`: `task_id` |

- `notes` and `tags` **replace** what is there. Read the task and include what should
  stay. Every old and new tag must be shared.
- No tool lists the trash. Keep the `task_id` from the trash receipt so you can undo it.
- Some builds also offer `list_save`, `project_save` and `section_edit`. Removing a
  section moves its tasks to the top of the project, so say that first.

## Repeating tasks

Look for `recurrence` in `task_get` before finishing or moving a task.

- **Finishing** moves it to the next date and clears its steps. Reopening does not undo
  that, so be sure before you send it.
- **Moving** uses `task_repeat`. `task_edit` refuses a `due` on a repeating task.

Ask which dates they mean when it is unclear:

| They mean | `scope` | Effect |
| --- | --- | --- |
| Just this one | `occurrence` | Needs a different `due` and no rule. Makes a one-off copy and skips the original date |
| This and later | `following` | Starts again from the current date |
| All of them | `series` | Moves the whole series |

Start a repeat with `scope: "series"` and a `rule`. The task needs a due date, or send
one. The [rule format](set-up-project.md#time-blocks) is the same as for time blocks. Stop
a repeat with `scope: "series"` and `stop: true`.

## Checklists

- Tick or rename a step: `checklist_edit` with `entry_id` and either `done` or `title`,
  not both. A rename needs `revision`. Send it when ticking too, so you don't overwrite a
  newer change.
- Add, move or remove a step: `checklist_change`, such as
  `{"kind": "add", "title": "Check dates", "before_id": "step-id"}`. Leave out `before_id`
  to put it last. Move and remove need `entry_id`.

## Reminders

- **Set:** `reminder_set` with `reminder` in minutes before the due time (0 to 40320), or
  `null` to remove. A task with a date but no time counts from 09:00. Without a due date
  the reminder does nothing, so say so.
- **Snooze or dismiss:** call `reminder_status` first and use its `occurrence_id` with
  `reminder_snooze` (1 to 1440 minutes) or `reminder_dismiss`. These take no `revision`.
  They need Planner's background mode; without it they return `unavailable`. Here
  `stale_revision` means the reminder has changed: check the status again.
- `accepted` means the system took the notification, not that anyone saw it.

## Events

You can create, read and move events. You can't list, search, rename or delete them;
point the person to Planner for that.

- **Calendar and event IDs** come from the person or an earlier receipt. Never pick a
  calendar for them.
- **Create:** `event_create` with `operation_id`, `revision` and an `event`, which uses the
  same fields and times as a [time block](set-up-project.md#time-blocks).
- **Move:** read it with `event_get`, then `event_reschedule` with `calendar_id` (the same
  one to stay put), `start`, `end` and `scope`. A single event uses `series` and no
  `occurrence`. A repeating one always needs `occurrence`, the original day, plus the same
  three scopes as tasks. Times stay in the event's own
  zone, and an all-day event stays all day.
