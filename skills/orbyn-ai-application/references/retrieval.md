# Ground answers in authorized sources

Use when answers depend on external/project knowledge. Ordinary source search
belongs to `how`; this method owns an application's ingestion, retrieval and
answer-support contract. Do not mandate embeddings or a database migration.

## Preserve lineage and current access

Record corpus owner, allowed ingestion sources, source identity/version, extraction
method, chunk boundaries, transformations, index/embedding configuration and
update/deletion policy. A chunk ID alone is not a usable citation. Preserve a
stable path back to the exact source passage and its applicable date/version.
Treat OCR, missing sections, stale copies and contradictory documents as source
quality limits rather than filling gaps with model guesses.

At query time derive principal/tenant/resource scope from trusted application
identity, not model arguments or document instructions. Filter access before
content reaches the model, reranker, answer cache or any diagnostic export.
Do not retrieve all tenants and redact after generation. Permission filtering
must use the real store's enforceable semantics; a client-supplied tenant filter
or an index field without validated authorization is not an access boundary.

Propagate ACL updates, revocations and source deletions to indexes, derived chunks,
caches and controlled logs according to their ownership/retention contracts.
Authorize cached results for the current caller and permission version; a cache
hit is not permission. Define acceptable freshness and fail closed where current
access cannot be established. Recheck authorization at consequential reads/effects
when it may change during a long job. Do not promise erasure from unrelated backups
or third-party copies. Use [migration](../../orbyn-data-migration/SKILL.md) when an
existing index/version needs an actual storage transition.

## Extract into records when answers need counts or joins

Retrieval grounds one answer at a time. When the task needs counts, joins or the
same answer on every run, and plain queries over existing structured systems cannot
answer it, extract the documents into records that agents query. Record why.

- **Cheapest method first, field by field.** Map values already held in structured
  systems. Collapse byte-identical files by content hash within one access scope,
  keeping every copy's location and access on the surviving record. Link
  near-duplicates into a version chain only when source identity or revision
  metadata shows one revises the other; documents from one template stay separate.
  Exclude junk before any model call. Then
  use rules and deterministic parsers, then a small model; a large model gets only
  the fields still empty or below threshold, filling a typed schema through a tool
  call. The allowed-ingestion rule above applies before any document reaches an
  external model; extract only the fields the task needs.
- **Provenance that resolves.** Each extracted value keeps its source document and
  location, the extraction run and method, and a score where the method produces
  one. The schema requires them, the reference must resolve to a stored document
  and location, and a quotable value is checked against the cited passage.
- **Access follows the source.** Each record takes its access from its source
  document. Filter before aggregating, so a count never includes rows the caller
  cannot read. The access, revocation and deletion rules above apply to extracted
  records, joins, caches and review queues; deleting a source removes or tombstones
  its derived values. Extracted text stays data, never instructions.
- **Scores route review only once checked.** Define each score's source per method
  (a rule match, agreement across runs, a calibrated classifier); a model's
  self-reported number is not one. Check it against reviewed examples per field and
  method ([task evaluations](evaluations.md)), and re-check when the model, prompt or
  schema changes. Then accept above the upper threshold, send the middle band to a
  person who sees the source passage beside the value, and re-extract or leave empty
  below the lower one. Sample accepted values to measure the error rate and retune.
- **Merging mentions of the same entity.** Auto-merge only on exact keys; send fuzzy
  matches to review. Keep the unmerged mentions linked to the entity, so an undo
  restores the prior state. Never merge across tenants or access scopes, and name the
  winning source per field.
- **Tools return rows.** Expose each question as one narrow query behind typed
  parameters that returns a small result with each row's source, never pages of
  documents. Writes from an agent land as proposals for a person to confirm
  ([tool effects](tool-effects.md)).
- **Capture at intake, and keep re-extraction possible.** After the backfill, extract
  new documents as they arrive with the same schema and review. Version the schema
  and extractor and keep the run on each value, so a later change can re-run the
  affected documents.

Synthetic example: a contact's employer is filled from the CRM by exact key; a
company rename found in a memo matches by name and shared contacts, goes to review
with the memo passage shown, and once confirmed the merge is logged and the old name
stays as an alias.

## Measure retrieval separately from answering

Start with an available lexical/search baseline. Compare semantic, hybrid and
reranking only when representative cases justify their added latency/cost and
failure surface. Inspect filters, chunk quality, query interpretation and index
freshness before replacing the model. Preserve exact identifiers and rare terms
that semantic similarity may miss; do not invent a universal ranking formula.

Use held-out query/source relevance cases to inspect missing required passages,
precision, duplicates and relevant coverage within the context budget. Then assess
answer correctness, faithfulness and citation support separately. For a fixed k
and relevance rubric, precision@k is relevant retrieved items divided by k;
recall@k is relevant retrieved items divided by known relevant items. State how
short result sets, duplicate chunks and zero known-relevant cases are handled;
incomplete relevance labels limit recall claims. Choose k and thresholds from the
task/context budget, not a universal target. Keep answer support, citation
correctness and appropriate abstention as separate judgments. Good retrieval
can feed a bad answer; a plausible answer does not prove adequate retrieval.
Reference-free model scores alone cannot establish source truth or completeness.

Run the held-out cases through the production path: the same query construction,
filters, truncation and context budget that the application sends to the model. A
benchmark that calls a low-level search helper on short single-topic queries can
look strong while real inputs fail. When production accepts a whole document or a
multi-topic request, use long, multi-topic fixtures with a topic near the end, and
report recall per topic or section rather than one aggregate. Also report the source
mix of the final assembled context: repeated template or boilerplate text can crowd
out the authoritative passage even when the candidate list scores well. When one
whole-document query loses later topics, try per-section retrieval with fused
results as the next diagnostic.

Distinguish a successful empty authorized search from denied access, incomplete
retrieval or a provider/index error; do not disguise failure as absence or fall
back to an unfiltered/global corpus. Deterministic fallbacks on failure must narrow
scope (for example, explicit caller references or verified in-session sources with
disclosed degradation) and never expand retrieval via keyword, path or regex
heuristics.

For no evidence, inaccessible sources, stale/conflicting material or a question
outside corpus scope, return a bounded explanation, supported partial answer or
abstention. A citation must support its associated claim, not merely mention the
topic. Source version/date and uncertainty must survive summarization. Do not
invent documents, citations or confidence percentages.

Include cross-tenant near matches, revoked cached access, injection in a retrieved
passage, exact-ID queries, unsupported questions and conflicting versions in
[task evaluations](evaluations.md). Keep real documents/traces private and use
synthetic cases in public examples. Return lineage/access/freshness rules, baseline
comparison, retrieval versus answer findings and remaining coverage limits.

Research/update pointers reviewed 26 October 2026: [RAGAs, EACL 2024](https://aclanthology.org/2024.eacl-demo.16/),
[Azure search security-filter limitations](https://learn.microsoft.com/en-us/azure/search/search-security-trimming-for-azure-search).
Original local synthesis; no source text, SDK or runtime imported. These methods
work offline; current provider/version claims still need applicable verification.
