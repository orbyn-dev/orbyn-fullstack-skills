# Review progress

Use this to look at today and the last seven days and suggest what to move. Reading is
free to do. Each change needs the person's agreement.

## Read

Call `progress_get` with no arguments.

| Field | Meaning |
| --- | --- |
| `today.planned`, `done`, `left` | Counts for today. Planned is always done plus left |
| `today.tasks` | Today's tasks. `state` is `done`, `open`, `moved` or `dropped`; `blocked: true` may appear |
| `today.done_outside_plan` | Finished today but not planned for today |
| `week` | Seven days, newest first, starting with today. Counts only, no task names |

Read the numbers carefully:

- **`null` is not zero.** `null` means Planner kept no usable record of that day. Zero
  planned means nothing was planned. Leave `null` days out of any average.
- **`left` is not all still to do.** It includes `moved` and `dropped` tasks. Count the
  `open` ones to say what remains.
- **Only shared lists count**, so the numbers can be lower than Planner's Progress page.

**If `progress_get` is not offered,** say this build can't show progress history. With
`task_search` you can still offer today's tasks (`date` set to today) and unfinished ones
(`done: false`). Never make up planned or weekly counts from them.

**If it returns `message_too_large`,** say so and offer the same narrower search.

## Suggest

1. Give the result in two lines, such as "Today: 3 of 5 done, 2 still open. This week: 14
   of 20 done on the 6 days with a record."
2. Look for open tasks that won't fit today and, with `task_search`, unfinished tasks whose
   `due` has passed.
3. Offer a few numbered moves in a small table: task, now, suggested day, and why. Reasons
   come from the data: blocked, overdue, or too many on one day. Don't judge the person or
   guess why a day was slow.
4. Ask which ones to do. "1 and 3" means only 1 and 3.

Don't open notes just for a review. Titles and dates are normally enough.

## Change only what was agreed

Move each agreed task by following [daily work](daily-work.md#change-a-task), one at a
time, passing each receipt's `revision` to the next. A repeating task uses `task_repeat`;
for one date the scope is `occurrence`.

If one fails, stop and say which moves were saved and which were not. Finish with the
changes the receipts confirm. A moved task still counts in today's `planned` and `left`,
so don't promise that moving it improves today's numbers.
