---
name: orbyn-chrome-extensions
description: "Build, debug and prepare Manifest V3 Chrome extensions: manifest and permissions, service workers, content scripts, side panels, popups, chrome.* APIs, Web Store listings and rejections, from Chrome's bundled guide. Use orbyn-modern-web for ordinary web pages."
---

# Chrome extensions

Follow the consuming project's instructions and requested scope; use the
[portable defaults](../orbyn-workflow/references/project-policy.md) only where guidance is missing.

Use this when the work is a browser extension: `manifest.json`, content scripts, an
extension service worker, a popup or side panel, any `chrome.*` API, or getting a
listing through Chrome Web Store review. The method is Chrome's own
[chrome-extensions guide](references/upstream/chrome-extensions/SOURCE.md), bundled
with its topic references. Page-level HTML, CSS and JS inside the extension's UI
follow [orbyn-modern-web](../orbyn-modern-web/SKILL.md).

## Method

1. **Read the bundled guide's Part 1 in full** before writing code: its 20 mandatory
   rules are the common causes of an extension that loads but does nothing (state in
   service-worker globals, a side panel with no way to open it, `tab.url` without the
   `tabs` permission, `eval` in extension pages, icons that do not exist).
2. **Read the topic reference** for each API you touch, from the table at the end
   of `SOURCE.md`, for example `references/extensions/service-worker.md` or
   `references/extensions/permissions.md`, all under
   `references/upstream/chrome-extensions/`.
3. **Ask for the narrowest permissions.** Each permission and host pattern needs a
   reason a reviewer would accept. Prefer `activeTab` and optional permissions where
   the flow allows.
4. **Load it and test it.** Run the output checklist's permission items first, then
   load the unpacked build in a separate test profile the user chose, never their
   everyday one. Exercise every entry point (action, side panel, context menu, content
   script) and read the service worker's console. Worked failure: the popup works
   once, then loses its data after a minute; the service worker was stopped and its
   global variable went with it. Move the state into `chrome.storage` and test again
   after stopping the worker from `chrome://extensions`. When testing ends, pass or
   fail, remove the unpacked build from that profile, or tell the user it is still
   installed.
5. **Run the guide's output checklist** and report each item as checked or not.

## Web Store work

Do this only when the user is preparing a release or answering a rejection.

- **`CHROMEWEBSTORE.md`.** Create or update it from the bundled template
  (`references/webstore/chromewebstore-template.md`) only when the user asks to
  prepare a listing. It holds the listing copy, a justification per permission, the
  privacy disclosures and version history, all read from the real manifest and code.
- **Listing copy.** States what the extension does for the user, not how it is built.
  [Content design](../orbyn-content-design/SKILL.md) owns the wording.
- **Privacy policy.** Draft it from what the code actually collects and sends
  (`references/webstore/privacy-policy.md`). The owner reviews it and hosts it.
- **Before submission.** Walk `references/webstore/review-checklist.md` and report
  what fails.

## Where these rules override the source

1. **Submitting is the owner's act.** Uploading to the Chrome Developer Dashboard,
   publishing, filling its forms, paying the developer fee or replying to a reviewer
   needs the user; prepare the material and stop.
2. **Project files stay in scope.** Add `CHROMEWEBSTORE.md`, a privacy policy or
   other files only when the request covers them, never on every touch as the
   upstream suggests.
3. **Project conventions come first.** Where the project's style differs from the
   guide's (for example its `.then()` ban), follow the project's
   [language rules](../language-best-practices/SKILL.md); keep the guide's rules that
   prevent breakage.
4. **Credentials stay with the user.** OAuth client IDs, API keys and store
   credentials come from the user's own setup; never invent, commit or paste them.

## Read when needed

- Extension pages' HTML, CSS and client JS: [orbyn-modern-web](../orbyn-modern-web/SKILL.md).
- Threat-modelling broad host permissions, content scripts on sensitive sites or
  message passing: [security audit](../orbyn-security-audit/SKILL.md).
- Built-in AI in the extension: the guide's `references/extensions/prompt-api.md`,
  and [AI application](../orbyn-ai-application/SKILL.md) for the product behaviour.

## Source and updates

Bundled unmodified from [GoogleChrome/modern-web-guidance](https://github.com/GoogleChrome/modern-web-guidance/tree/9eb7c2884b645e85d6da1731fcaa96f5146f01a6/skills/chrome-extensions)
at `9eb7c28`, Apache-2.0, with its `LICENSE` and a `snapshot.json` of file hashes;
the upstream SKILL.md is `SOURCE.md`. Never edit or re-download them by hand:
`scripts/upstream_watch.py` opens an issue when upstream changes, and the refresh goes
through [upstream review](../orbyn-upstream-review/SKILL.md) in a reviewed PR.
