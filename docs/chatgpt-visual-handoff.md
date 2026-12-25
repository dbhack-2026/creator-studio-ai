# ChatGPT-assisted image handoff

The platform remains a CPU-first renderer. ChatGPT acts as the creative
director: research reviewed facts, write the narration and scene plan, request
original illustrated keyframes, visually review them, and hand the assets to
the renderer. No separate API key or paid generation provider is required by
the renderer. A ChatGPT session (or an authorized creative operator) must
supply the generated files; GitHub Actions cannot directly call ChatGPT's
consumer image-generation capability.

## Exact-scene workflow

1. Submit a Scene Plan v1 to MCP `prepare_visual_briefs`. The returned briefs
   retain the scene ID, subject, action, setting and narration.
2. Generate original imagery using ChatGPT, or supply an operator-created
   visual. Review the result for factual suitability and rights.
3. Set `CREATOR_VISUAL_ROOT` to a dedicated local project asset directory.
   Import a PNG/JPEG using the CLI:

   ```sh
   python -m creator_studio.visual_asset /path/to/original.png --origin chatgpt_generated --camera push
   ```

   Or call the local MCP `stage_original_image` tool with base64 image bytes.
   It returns a content-addressed `visual_asset` reference. Bounds: 8 MiB per
   image, 12 million pixels, 128 MiB aggregate local assets.
4. Change the corresponding scene's `media_strategy` to `provided_image`,
   remove its `graphic` and `visual_goal` fields (and compiler-managed
   `query` if present), attach the returned `visual_asset`. Submit using
   `create_video_from_plan` or the local production job CLI. Other scenes
   may still use stock or native animation.
5. The renderer snapshots validated image bytes, verifies SHA-256, performs
   a crop-safe push/pull/fixed camera treatment and assembles it with the
   existing narration and captions. Missing or altered bytes fail the scene;
   the engine does not switch to a bar, circle, or text slide.

This is deliberately local-only; it accepts original, operator-attested
images, not remote URLs, arbitrary MCP filesystem paths or a stock-license
bypass. The receipt distinguishes camera treatment from actual subject motion,
sets semantic verification to false, and requires editorial review.

## Next step

Build real object/layer animation on reviewed image keyframes or native 3D
scene assets. A moving camera over a still is not object animation and does
not satisfy the professional motion gate. Extend handoff only when actual
source assets can be safely transferred to the target runtime. No YouTube
publishing, paid API calls, or automatic editorial approval.
