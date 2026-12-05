# Name the problem in the field's words

Use this when the user asks for the expert terms for what they are building, or when
a vague description keeps producing plans that miss. The right term lets the user
ask an agent, a library search or a colleague for the known solution instead of
describing it from scratch.

Start from their files, code and own description, not a summary of it.

## When the description could mean more than one problem

List the two or three problems it could be. For each, give the term that names it
and the sign that tells it apart from the others, such as "a rate limiter, if the
limit is per caller; a scheduler, if the work must wait for a slot". Pick the most
likely one, say why, and continue with it. Ask only if the candidates lead to
plans that cost very different amounts to undo.

## The deliverable

1. **Terms, ranked by how much each would change what gets built.** Eight to twelve
   is typical; fewer is fine for a narrow problem. For each:
   - the term and its meaning in one plain sentence;
   - the part of the user's description it names;
   - one real project, paper or system that uses it that way, with a link;
   - what it lets them ask for ("an idempotency key on the create call").
2. **Two or three neighbouring fields** that solved the same shape of problem under
   other names, such as job queues for a build system or double-entry bookkeeping
   for an audit log. For each, say what carries over, where the analogy breaks and
   which terms it adds.
3. **What they did not mention but should care about**, such as failure modes,
   ordering, limits or the person who operates it.
4. **Their description rewritten** with the new terms, short enough to paste into a
   task brief.

## Sharper words to ask with

Examples of what naming unlocks, not a list to memorise.

- Game feel: *coyote time* (jump still works briefly after leaving a ledge);
  *hitstop* (a short freeze on impact); *impact frame* (one exaggerated frame at contact).
- Interface: *perceived latency* (how slow it feels, not is); *optimistic UI*
  (show the result before the server confirms); *progressive disclosure* (reveal
  detail on request); *information scent* (how well a label predicts its target).
- Systems: *liveness* (something good eventually happens); *deadlock freedom* (no
  tasks wait on each other forever); *linearizability* (each operation appears
  instant, in real-time order); *graceful degradation* (lose features, not service).
- Tests: *vacuously true* (passes because nothing was checked, such as an
  assertion over an empty list).

## Check every citation

Open each link and confirm it uses the term in that sense. Cut any citation you
cannot confirm; offline, say the links are unchecked rather than inventing them
([offline contract](../../orbyn-setup/references/offline.md)). A term with no
confirmed example stays only if it is the field's standard name, labelled as such.

This is planning input, not a plan: it changes no files and starts no work. When
the user wants the plan next, carry the rewritten description into the
[method](../SKILL.md#method).

Adapted from pstack's `reframe` skill
(<https://github.com/cursor/plugins/tree/b7b93c36be9bcc36a74db438e0fd385d660bc559/pstack/skills/reframe>,
MIT, Copyright (c) 2026 Lauren Tan; notice in this skill's LICENSE). Rewritten for Orbyn's scope and authority rules.
