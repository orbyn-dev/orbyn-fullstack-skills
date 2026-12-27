# Pin the design and active surface

Use for a supplied design/reference or ambiguous multi-page UI control. First
identify the actual candidate and positive app/page marker, account/fixture and
surface. Port or tab order alone is insufficient. After navigation or structural
actions, obtain fresh structure/snapshot and resolve handles again; stale DOM
handles or old coordinates do not prove the next action's identity. Reuse supported
browser/project tools and avoid probe-only production dependencies or bypassing
capture restrictions.

For Figma, resolve the supplied file/branch/node and retrieve relevant context plus
reference screenshot through the available authorized source. Split large contexts
by actual child nodes if needed, preserving parent layout constraints. A supplied
local image needs no Figma account/tool or mandatory node question. Missing access
leaves Figma-specific extraction unverified; it does not justify guessing metadata.

For a user-pasted or unpathed reference image, validate the image format and size,
stage it atomically in ignored local scratch or `orbyn-references/` (never commit
third-party screenshots to Git), and pass file paths via `argv`/environment
variables rather than shell interpolation. When clipboard access is unavailable or
headless, inspect what is visible in the conversation and ask once for the file path.
When gathering open visual references before building a taste study, follow
[reference discovery](taste-canvas.md#discovering-and-curating-references).

Map relevant nodes to existing primitives, sizes to semantic tokens, and exported
assets/icons to actual files/exports. For example, a 40px reference action might
map to the consumer's existing medium Button; record a local justified size override
if no equivalent exists. Do not change global defaults, paste generated styling,
invent a logo/icon export or shrink text to hide overflow. Retain original asset
license and reference identity. Keep this mapping inline for a small change; a
complex screen can use an existing design note. Compare the matched content,
theme and state under [visual parity](../../orbyn-workflow/playbooks/visual-parity.md).

## Rough-brief intake checklist

When starting from prose rather than Figma or live screens, pin six concrete dimensions before designing:

1. **Platform & viewport:** `web`, `mobile`, or `desktop`, plus target breakpoint or container width.
2. **Screen & task type:** primary user flow (e.g., settings form, comparison workspace, onboarding step).
3. **Section & task structure:** ordered regions from entry through primary action and recovery.
4. **Visual direction & density:** intended mood, spacing rhythm, and compact vs spacious hierarchy.
5. **Token & semantic colour roles:** check any existing repo `DESIGN.md` first; otherwise name explicit semantic colour roles rather than arbitrary hexes.
6. **Concrete UI component terms:** name specific controls (`segmented control`, `navigation bar`, `data table`, `disclosure drawer`) instead of vague requests ("modern bar", "clean box").

When the brief omits a real headline claim or concrete value proposition, leave the primary H1 slot explicitly unready—using a source marker (`<!-- claim pending -->` or `{/* claim pending */}`) or a visible placeholder indicator—and inform the requester rather than synthesizing generic marketing copy that might ship unnoticed.

## Targeted-edit preservation rule

For scoped revisions to an existing view, state the exact target region, geometry/width constraints, and affected interactive states. Enforce an explicit boundary: preserve all existing elements and apply one change at a time.

Reviewed inspiration, observed 2026-12-07: `google-labs-code/stitch-skills@7a82e1be` (`enhance-prompt`, Apache-2.0; independently written 6-dimension brief checklist and targeted-edit guard, no Stitch MCP boilerplate imported).
