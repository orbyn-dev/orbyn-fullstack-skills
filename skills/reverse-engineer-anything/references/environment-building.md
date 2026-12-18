# Build an agent environment from a recording

Read this only when the user asks for an environment bundle: a folder an agent
runner deploys, whose tools answer from what one recording of a real application
observed, with a task and checks. It needs a REA engine and its capture and export
operations, and for desktop apps a Linux build computer with a container runtime.
Discover what the connected server offers first. If a prerequisite is missing, say
which and stop; do not install it. Never publish or share the bundle yourself: it
carries the recorded responses and the capture's local paths.

## Web application

1. **Use a disposable target.** Record only against an instance the user confirms is
   seeded for testing: every write step mutates, adds, or removes records. Get
   confirmation before running any write scenario; REA never launches, seeds, or
   resets the application.
2. **Handle credentials and sign-in responses safely.** Ask the user for environment
   variable names rather than typing passwords in chat, and declare each variable as
   a capture secret so it is redacted from the record; values under 8 characters are
   never redacted. Declaring the login password does not scrub tokens, API keys, or
   session cookies returned inside sign-in response bodies when body capture is on.
   Use disposable test accounts with synthetic app data, keep `header_values` off,
   and flag every returned credential field with `secret: true` in `save_response`
   before recording; if you cannot tell which response fields carry credentials,
   build from a pre-sanitized HAR instead.
3. **Map before recording.** Find the login form and the calls behind the pages that
   list and edit the entities requested. A page behind sign-in needs a short
   recorded scenario that signs in.
4. **Record one scenario with a deadline on every step.** A step with no deadline
   hangs the capture and the client when its locator never matches. Declare
   `expected_status` on each request so a refusal fails its step instead of
   recording a read of nothing. Keep it to roughly 60 to 160 requests.
5. **Order the session so writes can be learned.** Read each collection two times
   before writing anything, revealing fields that vary on their own. Write through
   the UI, so
   requests carry the fields the UI sends. Keep the new object's id from the
   response; never guess an id or create a probe to learn the next one. Per write
   type, create two numbered scratch objects with varied text. After each write read
   the object back, then its list, before the next write. Leave over a second
   between creates so creation-sorted lists show their order. Update and delete
   both, reading back each time. Run on/off actions twice to learn whether they set
   or flip. Send every field on the first create and only the required ones on the
   second, so a served create does not demand fields a caller had no reason to set.
6. **Confirm every step completed** before checking coverage; a failed sign-in or
   write cancels the steps after it.
7. **Check coverage, then re-record at most twice.** Re-record only for a recording
   gap (a missing read-back, a missing list read, a write not confirmed, one call
   where two were needed). Stop when the cause is application behavior (the write
   changes other entities, or a later read contradicts the modelled effect) and
   report that write as withheld with its hint. Delete leftover scratch objects
   before each re-recording and use new names, since leftovers become seeded data.
8. **Export to a new directory** (a dry run first when offered). Tell the user how
   many tools answer from recorded state, which writes are served or withheld and
   why, the run command, any credential-named member warnings to review, and that
   the bundle holds recorded responses.

## Desktop application

Use this when the request is "build me an environment where the agent changes X in
app Y". You drive the app on the build computer, write the task and checks, export
and witness the result.

- **Ask once, up front,** only what the request leaves open: the app and the task,
  whether the user has a starting file, and whether to measure solve rates with
  which model and budget. When you cannot ask, take defaults (archive install,
  synthetic seed, no measurement unless the request asks), say which in the report,
  and go on.
- **Stop for the user** at a licence prompt (never accept one for them; name it and
  record their acceptance), at credentials (never in chat), and before seeding a
  signed-in state. By default sign-in and licence files are withheld from the seed
  so the receiver supplies their own.
- **The seed is synthetic.** Never put real personal data in it, and keep a seed
  made from the user's real data local.
- **Install the app only inside the build machine** of an environment the user
  requested, never on the host: from the archive first, then a vendor repository, then
  a package file, AppImage or tarball pinned by URL and SHA-256 supplied by the user.
  Do not fetch a vendor download page yourself. Sandboxed package formats may not run in the
  computer; say so and stop.
- **Drive only through the build computer's action operation.** Do not script the
  app or write its files another way. The one command you write is a reader that
  extracts values from a binary document for a check.
- **Write the prompt in the user's words and the app's terms,** naming the app,
  naming the document as a user would, and ending with the save unless the app
  saves itself. Never say how the file stores the change and never state the checks.
- **Write checks from the net change.** Keep checks that state only what the user
  did; drop what follows from how the app saves (format rewrites, renumbered lines,
  counters) and values it stamps (times, assigned ids, window sizes). Select
  elements by what they hold, never by position, and give the target a unique id or
  style in the seed. When an app may split text into runs, check the whole element
  text. Compare exact values so a typo fails. When no file shows the change, use a
  screen judge on a question with exact values, with examples before and after.
- **Witness each task in a fresh computer from the prompt,** as a solving agent
  would. Four stages must hold: a check fails on the seed, every check passes after
  the edit, a plausible near miss makes a check fail, and after a reset a check
  fails again. If the near miss passes, the checks are too loose; if a correct edit
  fails, a check is brittle. Fix, export again, and witness in a new computer. Cap
  witness attempts at three per task and report any remaining failure.
- **Lock files and first-run state** left in the seed can make the app refuse saves
  or show a wizard at every boot. Close the document before the seed checkpoint and
  treat "file is locked" in the witness as a seeded lock to remove.
- **Measure only when asked.** Show the tasks for approval first if the user wanted
  to review them. A task that is solved every time may be hardened with a longer
  chain of exact edits, facts read from a second document, near-identical
  distractors with guard checks, or edits that do not show once saved; if most failed
  attempts show the intended app change yet still trip a check, that check is brittle
  rather than hard.
- **Close every computer you start,** on success and failure, and report the bundle
  path, each task's prompt and checks with why they prove the edit, each witness
  stage, the seed's contents, scrubbed and unscrubbed files, limitations and the
  build time.
