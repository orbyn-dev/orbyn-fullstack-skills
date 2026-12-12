# Sentence patterns to catch

A reading aid for step 5 of the [edit](../SKILL.md#edit-the-passage), not a
pass/fail list. Fix a match only when it makes the sentence worse for its reader,
and read the whole result afterwards for meaning. Quoted text, user-authored voice
and exact product or API names stay as written.

## Words

- **Abstract metaphor nouns.** "Substrate", "wedge", "vector", "nexus", "primitive",
  "surface", "flywheel", "north star" usually stand in for a plainer word: base,
  add, way, part, screen, goal. Keep the word when it is the domain's literal term,
  such as an attack vector or a language primitive.
- **The fancy word.** "Utilize" and "leverage" mean use; "facilitate" means help;
  "numerous" means many.
- **"Is" in disguise.** "Serves as", "stands as", "boasts" and "features" usually
  mean is or has.
- **Synonym cycling.** One thing gets one name, repeated. A reader assumes a new
  name means a new thing.
- **Adverbs doing a number's job.** "Runs significantly faster" becomes the
  measured number, or is cut if there is none. Never invent the number.
- **Hollow modifiers ("quiet", "real").** Cut marketing filler such as "quietly
  powers", "quiet confidence", "real impact", "real results", "real-world", or
  "for real teams" when no concrete fact follows. Keep literal domain or UI
  terms such as "Quiet hours", "real device", or "real-time".

## Sentences

- **How it feels instead of what it does.** "SQL you can read" or "the database
  stays close at hand" names no mechanism. Say what happens, or cut a sentence that
  could sit unchanged in another project's docs.
- **Hidden actor.** "Queries are validated" becomes "the compiler validates
  queries", unless the actor is unknown or beside the point.
- **Two ideas in one sentence.** If the reader has to go back to parse it, split it.
- **Trailing "-ing" clause.** "..., ensuring reliability" or "..., highlighting the
  risk" adds no fact. Cut it or state the fact.
- **Forced contrast.** "Not just X, but Y" becomes the point itself.
- **Forced threes.** Use the number of items there are.
- **False range.** "From X to Y" only when X and Y sit on a real scale.
- **Mannered prose.** Aphorisms, personified code ("the parser wants"), rhetorical
  fragments, staccato two-word slogan chains ("Ship faster. Sleep better. Zero
  friction."), and decorative middot tagline chains ("Fast · Simple · Secure") in
  headlines, hero subheads, or product copy. Use the literal phrase, keeping chat
  or bullet fragments ([short by default](short-by-default.md)) and compact
  metadata pairs (`·`) intact.

## Over-compression

A fragment the reader has to decode is not short. Chat fragments and bullets are
fine ([short by default](short-by-default.md)); arrows, symbols and private
abbreviations are not. "Cache → stale; fix TTL" makes the reader decode; "the cache
serves stale entries, so fix the TTL" does not.

## Openers and closers

Cut praise or agreement openers, chatbot closers ("let me know if"), vague
attributions ("experts say"; name the source or cut it) and generic conclusions
("the future looks bright"; state the plan or fact).

Adapted from pstack's `unslop` and `technical-writing` skills
(<https://github.com/cursor/plugins/tree/b7b93c36be9bcc36a74db438e0fd385d660bc559/pstack/skills>,
MIT, Copyright (c) 2026 Lauren Tan; notice in this skill's LICENSE). Rewritten for Orbyn's scope and authority rules.
