# Film pipeline

Detail for MP4 delivery, step 6 of `SKILL.md`.

1. Use the original [motion-film exporter](../../orbyn-ui-design/examples/spatial-review/motion-films.md). Author a validated scene/beat specification and run the existing-tool pipeline; inspect actual probe/decode/playback receipts and unsupported parity cells.
2. Run `python3 scripts/check-code-only.py <source>` before rendering.
3. Run `python3 scripts/flash-check.py film.mp4` on the finished file; exit 1 means more than three flashes in a second, so fix the source and render again.
4. When the film carries words or a logo, also run `scripts/legibility-check.py` on a plate.
5. For audio-reactive frames, onsets and supplied lyrics, start with `python3 scripts/audio-bake.py` as [music timing](music-timing.md) shows.

## Timing and transparent layouts

For a seekable scene, let one timestamp drive every layer, including the pointer,
masks and labels. A preview can advance with elapsed time. An offline renderer
can call `renderAt(seconds)` or seek the existing timeline. Wait for assets and
layout before capture. Seed variation and sample physics from a known state.
Seek away and back to a contact frame and compare the result.

For N frames at rate F, sample indices 0 through N−1 at times i/F. Use the same
rate at encoder input and check decoded duration against N/F. At 30 fps, a
four-second shot ends on frame 119. Hold that frame on a non-looping seek past
the end. Wrap only a loop and inspect the motion across its seam.

For a grid, fit each scene once using the union of its moving bounds, including
negative offsets, open panels, shadows and pointer travel. Center that rectangle
in the cell and keep the transform fixed to avoid zooming as panels open.
Draw type and paths at output size with fonts loaded. Size permitted bitmap sources for
their largest projected footprint and inspect the delivered pixels at 100%.

If transparency is requested, keep the preview backdrop outside the render.
Use an alpha-capable output and inspect a decoded frame over light and dark
surfaces for fringes. Check that empty gutters have zero alpha. Deliver any
required opaque MP4 separately.
