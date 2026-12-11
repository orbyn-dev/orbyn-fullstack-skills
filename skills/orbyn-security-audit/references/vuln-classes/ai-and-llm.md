# AI and LLM systems

Use during an explicitly requested local source audit ([audit protocol](../protocol.md)) alongside [agentic AI](../threat-model/architectures/agentic-ai.md), [RAG](../threat-model/architectures/rag.md), and [tool credential boundaries](../threat-model/tool-credential-boundaries.md). Each class lists where it lives in code, what proves it at `path:line`, the traps that make a candidate false, and the fix at the owning boundary ([remediation patterns](../../../orbyn-security-remediation/references/finding-patterns.md)).

## Prompt role, compaction, and extracted provenance

- **Where it lives:** prompt builders, provider adapters mapping roles, history truncation/summarization/compaction helpers, and OCR, audio transcription, PDF hidden-text, or EXIF extraction pipelines.
- **Proof:** at `path:line`, untrusted text impersonates a system/developer message or tool response via raw string concatenation, provider role collapse during history compaction, or extracted OCR/PDF/EXIF channels stripped of source provenance before reaching model context that steers privileged tools.
- **False-positive traps:**
  - Every segment preserves typed roles and provenance through compaction and adapter conversion, and extracted media stays tagged as untrusted data.
  - Persuasive text changes only conversational prose with zero connected tools, memory writes, or downstream sinks.
  - System prompts stay structurally separated in API fields that caller input cannot set or overwrite.
  - Extracted OCR, PDF, and EXIF metadata is stripped or shown purely in UI rather than concatenated into planner or tool prompts.
- **Fix:** preserve explicit role and provenance metadata across adapters, compaction, and media extractors, and never rely on prompt instructions as an access boundary.

## Indirect injection, retrieval, and memory isolation

- **Where it lives:** RAG document ingestion, vector-store query builders, prompt caches, and persistent agent memory stores across sessions or tenants.
- **Proof:** at `path:line`, attacker-writable content (issues, uploaded docs, web fetches) enters retrieval or durable memory without tenant/ACL filtering in the query or cache key, crossing into another principal's context or altering privileged execution.
- **False-positive traps:**
  - Vector queries and prompt caches enforce principal and tenant ACL filters inside the data store call itself.
  - Persistent memory is scoped strictly per user and contains only preferences rather than executable policy or cross-user records.
  - Retrieved content feeds read-only summarization for the writing user's own session.
  - Memory writes pass strict schema checks and store only non-executable attributes scoped to the authoring user.
- **Fix:** enforce principal and tenant predicates in every retrieval query, memory read/write, and cache key, and keep untrusted retrieved text distinct from policy.

## Tool-schema and dispatcher disagreement

- **Where it lives:** JSON schemas, tool-call parsers, argument canonicalizers, dispatcher switches, and downstream SQL, shell, file, or HTTP tool handlers.
- **Proof:** at `path:line`, the tool schema admits field aliases, extra properties, duplicate JSON keys, loose type coercions, or free-form objects that the dispatcher or handler defaults interpret differently, or model arguments flow unvalidated to a dangerous sink.
- **False-positive traps:**
  - Strict schema parsing rejects unknown/duplicate keys and returns a canonical typed object consumed identically by validation and handler.
  - Each tool handler validates paths, URLs, and query identifiers against server-owned allowlists before execution.
  - Default values live in one canonical parser prior to authorization and confirmation checks.
  - Dispatcher rejects unknown fields and normalizes numbers, paths, and booleans before policy checks and execution run.
- **Fix:** reject aliases, duplicate keys, and extra fields at parse time, pass one canonical object from validator to handler, and validate sink arguments inside each tool.

## Auto-approval, confirmation, and delegated authority

- **Where it lives:** auto-approve prefix/pattern matchers, human-in-the-loop confirmation flows, sub-agent delegation wrappers, and MCP/tool credential handlers.
- **Proof:** at `path:line`, an auto-approval rule is bypassed via shell chaining, option flags, or path aliases; an approved tool call executes with mutated arguments, stale target, or replayed batch on retry/resume; or a tool executes under broad service/MCP credentials without checking the requesting user's authorization.
- **False-positive traps:**
  - Auto-approval parses the canonical command/path AST and falls back to explicit confirmation whenever parsing is ambiguous.
  - Execution hashes and binds the exact normalized tool name, arguments, target, principal, and single-use nonce from the displayed approval.
  - Delegated sub-agents and shared service tokens narrow scopes and re-check per-user permissions at the resource API.
- **Fix:** bind confirmations to canonical single-use digests, normalize before matching auto-approve rules, fail closed on unparseable inputs, and enforce caller permissions per tool call.

## Workspace-supplied agent config and tool pinning

- **Where it lives:** loaders reading repo/workspace agent configs, lifecycle hooks, instruction files, MCP server definitions, and stored OAuth/tool definitions.
- **Proof:** at `path:line`, untrusted workspace files spawn processes, modify tool endpoints/credentials, widen permissions, or inject instructions before explicit user workspace trust, or a client reuses approved tool grants and credentials after an MCP server changes tool definitions or reconnects.
- **False-positive traps:**
  - Workspace hooks, custom MCP servers, and elevated settings remain disabled until an explicit user trust confirmation for that workspace path.
  - Approved tool definitions are pinned by content hash so schema or description edits invalidate prior approval.
  - OAuth tokens and callbacks bind tightly to authenticated server identity and current user session.
- **Fix:** gate workspace configs and hooks behind explicit pre-execution trust, pin tool definitions by digest, and bind MCP credentials to verified server identity.

## Model artifact loading and inference leakage

- **Where it lives:** checkpoint loaders (`torch.load`, `pickle`, `from_pretrained`), model registries, inference endpoints returning `logprobs`/`logits`, and tenant fine-tuning routers.
- **Proof:** at `path:line`, model weights or tokenizers load with unsafe deserialization, `trust_remote_code=True`, or unpinned mutable refs; or inference APIs expose raw logprobs/confidence scores over protected models or route a tenant-tuned model to another tenant.
- **False-positive traps:**
  - Models load strictly from `safetensors` with `weights_only=True`, remote custom code disabled, and SHA-256 artifact digests verified before load.
  - Fine-tuned adapters enforce tenant isolation at the router and model registry before inference.
  - Logprobs or scores are omitted or restricted to the owning tenant over non-sensitive public models.
- **Fix:** pin model artifacts by digest, require safe tensor formats with remote code disabled, isolate tenant fine-tunes, and withhold raw logits on sensitive models.

## Filter parity, telemetry exposure, and terminal output

- **Where it lives:** input/output moderation hooks, streaming/fallback model handlers, LLM trace/telemetry exporters (`langsmith`, training collectors), and terminal/UI renderers.
- **Proof:** at `path:line`, safety/policy filters are skipped on streaming chunks, retries, fallback models, error handlers, or caller flags; sensitive prompts/credentials flow into external providers, traces, or training datasets without tenant isolation/redaction; or unescaped model output emits raw ANSI terminal escapes or active markup.
- **False-positive traps:**
  - Guardrails wrap the unified transport client across streaming, retries, and fallbacks, evaluating canonical decoded text with no caller bypass flag.
  - Telemetry and provider exports strip secrets/PII, propagate tenant deletion, and exclude restricted data from training sinks.
  - Terminal and stored UI views strip ANSI control sequences and apply context-appropriate output encoding.
  - Streaming aggregators and fallback model adapters run the identical guardrail interceptor used by primary synchronous calls.
- **Fix:** apply deterministic policy checks uniformly across streaming, retry, and fallback paths, redact telemetry/training exports with retention parity, and strip ANSI escapes before terminal output.

## Source

Independently authored for read-only source review; reviewed for ideas from [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) (MIT).
