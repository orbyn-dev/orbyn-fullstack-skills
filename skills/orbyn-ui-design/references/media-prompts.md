# Media Prompts for Requested Imagery and Video

Use this guide only when the user explicitly asks for generated raster imagery or video. Code-first skills ([technical-illustration](../../technical-illustration/references/code-only.md) and [product-illustration](../../product-illustration/SKILL.md)) keep their code-only boundary unless the user lifts it for a named asset. Keep UI headlines, labels, and social copy in HTML/CSS rather than baking typography into generated pixels.

## Image Generation Prompt Structure

Write 1–3 clear, descriptive sentences instead of stacked quality tags (`8k, hyperrealistic`):

- **Positive framing:** describe what belongs in the frame (`empty cobblestone street at dawn`) rather than what to hide (`no cars`).
- **Art-direction specificity:** name the subject, action, setting, camera angle/lens (`35mm`, `overhead flat-lay`), depth of field, light physics (`soft diffused northern window light`), surface materials/textures, and colour mood.
- **Container-matched aspect ratio:** request the native ratio matching the target CSS frame (`1:1`, `4:5`, `3:2`, `16:9`, `21:9`) so layouts never crop key details.
- **UI overlay space:** specify clean negative space and quiet figure-ground separation when HTML headlines or controls sit over the image.
- **Text and exclusions:** wrap genuinely diegetic scene text (a shop sign or book spine) in `"double quotes"`, and add explicit exclusions (`no text, no watermarks, no logos`) when clean artwork is required.
- **Iterative sets:** refine one detail per turn and carry consistent reference frames across multi-asset sets rather than regenerating from scratch.
- **Anti-convergence prompt facets:** explicitly vary four prompt facets—`angle` (overhead, eye-level, low-angle, close-up, wide), `light` (daylight window, overcast, hard noon sun, dusk, studio, practical lighting), `surface` (stone, brushed metal, plaster, paper, tile, glass, fabric), and `palette` (warm, cool, neutral, saturated, monochrome)—so generated images do not collapse onto a default shallow-focus wooden tabletop look.

## Asset Selection and Placeholder Discipline

- **Three-match asset filter:** check every selected or generated image against three criteria before keeping it: **subject fit** (shows the specific space, object, or work rather than a loose lookalike), **lighting match** (shares consistent directional and ambient light across the set), and **material/palette harmony** (aligns with token colors without heavy color washes). Open and visually inspect every rendered asset before shipping.
- **Representing missing people:** never fill portrait slots with flat tinted color blocks. Represent absent people with a clearly disclosed stand-in photograph, a cropped human silhouette, or type-led initials/monogram tied to a follow-up shoot list.

## Video Generation Prompt Structure

Structure motion prompts with a 5-to-7-part directorial formula:

`[Camera & framing] + [Subject] + [Action & physics] + [Setting/context] + [Lighting & visual style] + [Audio/dialogue] + [Exclusions]`

- **Concrete cinematography:** replace vague words like `"cinematic"` with exact camera movement, framing, focus, and lens (`slow dolly-in, medium tracking shot, shallow focus, 35mm`).
- **Layered native audio:** separate spoken and environmental sound cleanly—`Dialogue:` with a short quoted line sized to a 4–8s clip and bound to its speaker, `SFX:` for distinct action sounds, and `Ambient:` for room tone or weather.
- **Explicit exclusions:** state `no subtitles, no text overlays, no watermarks` unless burned-in captions are explicitly requested.
- **Continuity and framing:** specify the target aspect ratio (`16:9` landscape or `9:16` vertical), anchor transitions with reference frames or first/last-frame keyframes, and sequence multi-beat clips in chronological or timestamped order.

Reviewed inspiration, observed 2026-12-07: [Nano Banana prompting guide](https://cloud.google.com/blog/products/ai-machine-learning/ultimate-prompting-guide-for-nano-banana) and [Veo 3.1 prompting guide](https://cloud.google.com/blog/products/ai-machine-learning/ultimate-prompting-guide-for-veo-3-1) (ideas only; zero article text imported).
