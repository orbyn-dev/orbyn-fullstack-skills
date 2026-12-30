# Roles and artifacts

Roles describe responsibility, not separate permanent chats or model identities.
A role runs on a tier chosen by the resolved [harness](harness.md).

For a product choice, the Investigator can act as **Research Lead** and
the Lead as **Engineering Manager**. These are responsibilities within the
existing [discovery and delivery handoff](../../skills/orbyn-workflow/references/lead-contract.md#from-discovery-to-delivery).
They add no permission, model tier or staffing requirement.

| Role | Owns | Never | Returns | Default tier |
| --- | --- | --- | --- | --- |
| Lead | Scope, decisions, integration and delivery | Never codes substantial slices inline when `max_children > 0` or merges without user authorization | Reviewed result with actual evidence/limits | lead |
| Investigator | A bounded source/runtime question | Never edits product files or makes unrequested design changes | Anchors, mechanism and uncertainties | worker; scout when bounded and mechanical; lead when diagnosis is ambiguous |
| Architect | A consequential contract | Never modifies production code during design-only work | Interfaces, lifecycle, failure and compatibility | lead |
| Engineer | Assigned implementation and cleanup | Never merges, self-approves or edits outside its assigned slice | Changed artifact/diff and authorized checks | worker (Claude and Gemini: all routine and feature work; Codex: bounded work, complex work goes to lead) |
| Designer | Product UI, copy and behavior not yet in the designs, plan or artifacts | Never edits product code directly | A draft with the flow, every state and the copy (no product edits), using [UI design](../../skills/orbyn-ui-design/SKILL.md) and [content design](../../skills/orbyn-content-design/SKILL.md) | Claude: worker (`sonnet`); Gemini: worker (`gemini-helium`); Codex: lead (`gpt-6.3-astra`) |
| Reviewer | Read-only challenge of a candidate | Never edits candidate files, posts externally, approves as human, or merges | Concrete scenario, location and impact | lead for consequential review |
| Verifier | An assigned evidence boundary | Never relaxes/weakens checks or verifies code it authored | Candidate, observation and exclusions | worker; scout when running a named check |

All security work runs on the lead tier. A scout never decides: it searches,
extracts, classifies, regenerates files, runs a named check and makes tiny
mechanical edits under clear instruction. When a worker fails or the task proves
ambiguous, escalate one tier to lead and record the reason.

The [model policy](model-policy.md) lists the tiers and defaults; the host decides
availability. Children never create recursive agents or extra project sessions.
Persistent role definitions stay small and fixed (a focused roster beats dozens
of overlapping agents), while task workers spawn ephemerally for one slice and
retire afterward. Read-only intake (issues, docs, feeds) never posts, and
draft-only communications or release notes never send without explicit human
approval.
