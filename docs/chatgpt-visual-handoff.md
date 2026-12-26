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

## Region-directed 2.5D motion

A reviewed `visual_asset` can optionally include a `motion` object with:

- `effect: "directional_flow"`
- `polygon`: 3–12 normalized convex source-image points, fitted to the
  visible material rather than its housing or background
- `direction`: two signed normalized components in source-image x/y axes
- `focus`: normalized source-image point for a motivated close-up
- `zoom`: 1.2–2.4 detail magnification
- `cut_fraction`: 0.25–0.65 of the narration duration

The local renderer streams bounded frames with directional texture
displacement and advection-like particles restricted to the polygon, then
cuts from the wide composition to the focused detail. Input identity includes
the motion direction. The produced motion receipt states the actual cut,
native resolution and rendered frame count. Downstream job output can remain
1080 × 1920 while animation is sampled natively at up to 1280 pixels on its
long edge and 24 fps.

This is not fluid physics, a general-purpose object-animation model, or
verified real-world subject motion. Requiring editorial review is intentional.
Unrecognized or invalid direction fails rather than silently replacing the
visual with a slide. For videos longer than 20 seconds, split into scenes.

## Independent actor layers and matched detail plates

An original image can now carry `motion.effect: "layered_scene"`. This is
a separate local 2.5D compositing route, not a fluid simulation or a
text-to-video model. Start with an original, reviewed clean background
plate (e.g. a ChatGPT image edit that removes moving vehicles), then stage
the original with the objects and an independently generated, visually
matched detail keyframe. All three assets are SHA-256-verified.

The motion object takes:
- `source`: the staged original image with the actors (no nested motion).
- `detail_source`: staged matched detail image or null to reuse the background.
- `actors`: 1–6 layers in explicit back-to-front order, each with a
  normalized source polygon and 2–8 path keyframes. Each keyframe has
  `at` (0 to 1 over the wide shot), `center` (normalized canvas x/y),
  and `scale` (0.25–2.5). Paths must span 0–1 and actually move.
- `wide` and `detail`: each has normalized `focus` and `zoom` (1–2.8).
- `cut_fraction`: 0.25–0.75 of the scene.
- `flow`: optional existing directional_flow descriptor on the detail
  plate, or null. Its region and direction control a separate mask effect.

The renderer composites actual cutout pixels independently along each path,
then cuts to the separate detail asset and animates its reviewed flow region.
Native animation is sampled at 24 fps up to a 1920-pixel long edge. Source
resolution is recorded separately; exporting in Full HD does not invent
source detail. No external calls or arbitrary user paths occur in the render.
There is no automatic matte extraction, 3D reconstruction, wheel rotation,
occlusion modeling, or physical flow simulation. Bad paths, missing assets
and invalid direction fail rather than silently becoming a card.

The previous city scene is a proof of concept, not a topic-specific code
path: new projects supply their own aligned clean plate, actor-containing
source, hand-authored masks and trajectories, and matched detail. The human
review must check perspective, occlusion, contact shadows, visual continuity
and actual action. The professional gate is unchanged; the layered route
does not earn verified-moving-footage credit simply from its metadata.

## Environmental motion extension

The existing `layered_scene` descriptor can optionally include
`environment: {"wide": [...], "detail": [...]}`. Each shot admits up to
three independently authored convex regions. Each effect contains
`kind` (`advected_water` or `reflected_light`), `polygon`, `direction`,
`speed` (0.15–2), and `strength` (0.05–1). Regions operate in the source
coordinates of their own shot. Use `flow: null` when the detail shot uses
the new environmental effects.

The water treatment transports the high-frequency detail of the original
image using overlapping phase-shifted textures and animates the underlying
broad wave shape. Small, faded highlight trajectories travel independently
through the masked area. The reflected-light treatment transports existing
surface texture more gently. Neither is a physical fluid, optical or
reflection simulator. All effects are constrained to the supplied mask.

Actor tracks can optionally include `grounding: {"shadow": 0.8,
"reflection": 0.5}` (0–1), giving a small perspective-scaled contact
shadow and warm ground highlight following the actor. Configure these only
for grounded actors: the layer cannot infer true ground planes, lighting
directions or occlusions. The actor masks and paths remain hand-authored.

Each camera shot can also specify `end_focus` and/or `end_zoom` to
interpolate a smooth crop path while the actor and environmental tracks
continue. Existing descriptors without these fields retain their behavior.
Each render records environmental effect types and grounded actor counts.
No change to the editorial acceptance threshold or moving-media provenance
eligibility is made by this implementation.
