# Sentence patterns to catch

A reading aid for step 5 of the [edit](../SKILL.md#edit-the-passage), not a
pass/fail list. Fix a match only when it makes the sentence worse for its reader,
and read the whole result afterwards for meaning. Quoted text, user-authored voice
and exact product or API names stay as written. Single words, formal transitions
("Additionally"), mixed registers, or non-native synonym shifts appear in ordinary
human writing—rely on **clusters and clarity**, never automated detectors or
single-word bans. Model habits also drift over time (for example, heavy em-dash
flourishes shifting to flat short period/comma cadence), so treat these as living
heuristics rather than a fixed word filter.

## Words

- **Abstract metaphor nouns.** "Substrate", "wedge", "vector", "nexus", "primitive",
  "surface", "flywheel", "north star" usually stand in for a plainer word: base,
  add, way, part, screen, goal. Keep the word when it is the domain's literal term,
  such as an attack vector or a language primitive.
- **The fancy word.** "Utilize" and "leverage" mean use; "facilitate" means help;
  "numerous" means many.
- **High-density editorial cluster.** Essay-mode favorites such as "delve",
  "tapestry", "testament", "interplay", "intricate", "pivotal", "foster",
  "underscore", "showcase", "vibrant", and "meticulous". One literal use on its
  own is fine; several packed together point to padded prose.
- **"Is" in disguise.** Stand-ins such as "represents", "marks", "operates as",
  "functions as", "serves as", "stands as", and "holds the distinction of"
  usually mean is, while "boasts" and "features" usually mean has; cut padded
  role circumlocutions ("ventured into design as a lead" becomes "was a design
  lead").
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
- **Forced contrast.** Watch all three negative-parallelism frames: "Not just X,
  but Y", categorical "Not X, it's Y", and reversed "Y rather than X"
  ("prioritizing A rather than B" when stating the actual choice directly is clearer).
- **Significance puffery and vague links.** Cut unsupported claims about
  "broader trends", "wider history", or "shaped discussions about..." unless
  evidence backs them; replace vague "associated with" or "in connection with"
  with the concrete relationship.
- **Defensive hedging disclaimers.** Cut unprompted caveats ("should be treated
  as X rather than Y", "does not by itself establish...") and gap-drawing filler
  ("while specific details are not widely documented...", "based on available
  information...") when no genuine ambiguity or missing source exists.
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

## Formatting and artifacts

- **Inline-header list and bold sprawl.** Do not force every list into `- **Bold
  Label:** ...` blocks when plain bullets or short prose read faster; curb heavy
  bolding in running text and repeated H1 or horizontal-rule clutter.
- **Leaked templates and citation tokens.** Strip unfilled placeholders (`[Year]`,
  `YYYY-XX-XX`, `INSERT_URL`, `example.com/...`) and internal retrieval tokens
  (`oaicite` markers, stray footnote arrows) before handoff.
- **Punctuation cadence.** Judge rhythm across the passage: neither em-dash
  overuse nor flat, monotonous period/comma clauses makes prose natural.

## Openers and closers

Cut praise or agreement openers, chatbot closers ("let me know if"), vague
attributions ("experts say"; name the source or cut it) and generic conclusions
("the future looks bright"; state the plan or fact).

Adapted from pstack's `unslop` and `technical-writing` skills
(<https://github.com/cursor/plugins/tree/b7b93c36be9bcc36a74db438e0fd385d660bc559/pstack/skills>,
MIT, Copyright (c) 2026 Lauren Tan; notice in this skill's LICENSE). Rewritten for Orbyn's scope and authority rules.
Reviewed inspiration (ideas only, no text imported): `Wikipedia:Signs of AI writing`
(<https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing>, RevID `1391119908`,
`CC-BY-SA-4.0`, observed `2026-12-13`).
