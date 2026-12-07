# Design Archetypes

The [Orbyn house style](../house-style/README.md) remains the default quiet monochrome baseline for a new app without a visual direction. When a distinct visual family is requested, pick one of these 13 original, contrast-verified, MIT-licensed starting systems instead of inventing tokens from memory or copying third-party brand assets.

## Catalog

| Archetype | Polarity | Category | Font pair | Accent | Best fit |
| --- | --- | --- | --- | --- | --- |
| [Obsidian Devtool](obsidian-devtool.md) | `dark` | `developer-tools` | `Inter` + `JetBrains Mono` | `#8592FF` | Issue trackers, CLI companions, dark workbenches |
| [Ivory Editorial](ivory-editorial.md) | `light` | `editorial-ai` | `Source Serif 4` + `Plus Jakarta Sans` + `IBM Plex Mono` | `#A84226` | Long-form writing tools, research essays, editorial AI |
| [Monochrome Stage](monochrome-stage.md) | `mixed` | `platform-builder` | `Geist` + `Geist Mono` | `#0A0A0B` / `#0055D4` | Developer platforms, deployment consoles, hairline grids |
| [Signal Fintech](signal-fintech.md) | `mixed` | `fintech-data` | `Plus Jakarta Sans` + `JetBrains Mono` | `#4338CA` | Payment ledgers, treasury portals, tabular dashboards |
| [Blueprint Infra](blueprint-infra.md) | `light` | `infrastructure-docs` | `Space Grotesk` + `IBM Plex Mono` | `#0B6E4F` | API references, SDK docs, technical specifications |
| [Listening Room Dark](listening-room-dark.md) | `dark` | `media-audio` | `DM Sans` + `Instrument Serif` | `#22C56E` | Audio players, podcast studios, curated media libraries |
| [Broadsheet News](broadsheet-news.md) | `light` | `news-publishing` | `Newsreader` + `Inter` + `IBM Plex Mono` | `#1A4D8F` | Digital editions, policy journals, multi-column digests |
| [Studio Workspace](studio-workspace.md) | `light` | `productivity-saas` | `Inter` + `JetBrains Mono` | `#262522` | Collaborative docs, project workspaces, calm app shells |
| [Gallery Minimal](gallery-minimal.md) | `mixed` | `showcase-retail` | `Instrument Sans` + `Inter` | `#0058CC` | Hardware showcases, photography-led catalogs, retail |
| [Industrial Console](industrial-console.md) | `dark` | `operations-telemetry` | `IBM Plex Sans` + `IBM Plex Mono` | `#38BDF8` | Fleet monitors, incident queues, hardware telemetry |
| [Soft Consumer Mobile](soft-consumer-mobile.md) | `light` | `consumer-marketplace` | `DM Sans` + `Inter` | `#C8284B` | Booking flows, consumer storefronts, mobile marketplaces |
| [Chambers Executive](chambers-executive.md) | `light` | `enterprise-advisory` | `Libre Baskerville` + `Inter` | `#0F5E5E` | Advisory practices, legal briefs, executive portals |
| [Atmospheric Glass](atmospheric-glass.md) | `dark` | `glass-ambient` | `Inter` + `JetBrains Mono` | `#93C5FD` | Ambient telemetry hubs, spatial control decks, backdrop panels |

## Inspect with `design_catalog.py`

```bash
python3 skills/orbyn-ui-design/scripts/design_catalog.py list
python3 skills/orbyn-ui-design/scripts/design_catalog.py list --polarity mixed
python3 skills/orbyn-ui-design/scripts/design_catalog.py search fintech-data
python3 skills/orbyn-ui-design/scripts/design_catalog.py show obsidian-devtool
```

When an optional gitignored local `orbyn-references/voltagent-awesome-design-md/` snapshot is present, `design_catalog.py` also indexes it and prints each entry's detected licence notice. Never copy or commit non-redistributable `getdesign.md`-licensed files into a public repository; adapt only open-licence principles, scrub any third-party brand tokens, and re-verify contrast with `scripts/colour_contrast.py`.
