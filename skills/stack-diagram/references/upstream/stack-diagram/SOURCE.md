# stack-diagram source record

This is an inactive provenance record, not an agent entrypoint. The skill derives from
stack-diagram by caru-ini (MIT). The pin, `26a1b747afa04571d7a58e15d769a09b90cf92b3`, is the
revision the original hashes in `source-manifest.json` were taken from:
<https://github.com/caru-ini/stack-diagram/tree/26a1b747afa04571d7a58e15d769a09b90cf92b3/skills/stack-diagram>.
`LICENSE` is the upstream root notice, unchanged. It is used in place of the skill-level
copy, which differs only by a note about the font files left out here. `LICENSE-Orbyn.txt`
covers Orbyn adaptations and additions. Use the maintained `stack-diagram` skill.

`source-manifest.json` lists every shipped file by its path under the skill root, with its
upstream path and its original and maintained hashes. `snapshot.json` pins this folder.
Editing a listed file means refreshing both records.

## Selected

`assets/template.html`, `assets/generic/` (five pictograms, unchanged), `references/geometry.md`,
`references/tsx.md`, `scripts/build.py`, `scripts/render_png.py`, `scripts/fetch_icons.py`,
`scripts/to_drawio.py`, and the `SKILL.md` workflow (including Google Cloud, Azure and
Kubernetes icon support, 16px multi-edge face spacing, codebase discovery from manifests
and config, and local `.drawio` verification guidance). Icon and vendor guidance moved from
`SKILL.md` to `references/icons.md`, `references/aws.md`, `references/gcp-azure.md`,
`references/kubernetes.md`, and `references/build-and-render.md`.

## Excluded, never copied

- `assets/fonts/`: Geist and JetBrains Mono woff2 files, their OFL texts, README, and
  Google Fonts `extFonts` URLs in `to_drawio.py`.
- `docs/*.png`, `README.md`, `.github/workflows/release.yml`, `.gitignore`.
- The template's "made with" link and the instruction to keep it.
- Install commands, host-specific claims, the publishing delivery option (`share.py`),
  the 12px tile radius (`f333b4716…`), Tencent Cloud and Alibaba Cloud fetchers (`9d785ce2…`),
  and automating `app.diagrams.net`.

## Changed

- Fonts: system stacks only. `%%FONT_*%%`, `@font-face`, `--fonts`, and draw.io `extFonts`
  are gone.
- Logos: nothing branded ships. `fetch_icons.py` is offline unless given `--allow-network`,
  refuses a folder Git would commit, and falls back to `assets/generic` and records it.
- Fetching: https only, no URL credentials, https-only redirects, size limits, socket and
  total timeouts, type taken from bytes, slug validation. Upstream deletion of `<name>.*`
  now spares non-icon files. `k8s/` specs read only one pinned `kubernetes/community` commit
  (`307ae50e8e4246de172f195c73e3f026b4f0c7ff`) from `raw.githubusercontent.com`.
- SVG: new `scripts/sanitise_svg.py`, an element allowlist applied at fetch and again at build.
- `build.py`: `%%CREDITS%%` from the manifest, `%%TITLE%%`, `%%KICKER%%`, `%%LEDE%%` and
  `%%FOOT%%` placeholders, a view-time load check, atomic writes.
- `render_png.py`: stdlib DevTools pipe (`open_page`) to an existing Chrome, sandbox on,
  no install path, a network request fails the render, default capture `.page` so the legend
  and credit stay in the PNG.
- `to_drawio.py`: shares `render_png.open_page`, `evaluate`, and `write_atomic` (no Playwright
  dependency), preserves `sys.path` setup for `python -I` / `PYTHONSAFEPATH`, enforces
  `repo_guard` for fetched logos (with `--allow-tracked` opt-in), rejects any remote network
  request before writing, uses system font stacks without `extFonts`, and HTML-escapes edge
  labels.
- `template.html`: higher muted and accent contrast in the light theme, keyboard focus on the
  scroller, reduced motion, 8px tile radius, and `group gcp` / `group azure` styles.
- Eight original pictograms in `assets/generic`: box, branch, check, database, document, folder,
  link, terminal.

Source identity is not runtime proof.
