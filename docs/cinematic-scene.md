# Native full-frame cinematic scene candidate

The local Scene Plan v1 accepts an explicit new visual strategy:

```json
{
  "scene_id": "flow",
  "narration": "Water travels through a network of pipes.",
  "subject": "water distribution pipe",
  "action": "flowing",
  "setting": "utility tunnel",
  "media_strategy": "cinematic_scene",
  "cinematic_scene": {
    "model": "pipe_flow",
    "flow_speed": 1.2,
    "cut_fraction": 0.48
  }
}
```

The existing clip production and MCP scene-plan entry points accept this
strategy. Unlike a still-image camera move, the local Blender worker changes
water mesh vertices and independently advects small surface details. A wide
and a close perspective camera show the same continuing scene, with an
intentional cut. Scene geometry, lighting and occlusion are rendered in 3D.
The flow is illustrative rather than computational fluid dynamics.

The first scene preset is a pipe cutaway. It is **not** a generic text-to-video
model: other subjects need their own original scene models or an operator-
supplied moving asset. The renderer is local-only, 1.5–8 seconds per clip,
native 12 fps and 360-pixel short edge, CPU Cycles, 12 samples per frame.
Export resolution and frame rate can be higher, but that does not increase
native detail or the number of genuinely rendered poses. The engine uses
a temporary frame directory and a bounded subprocess timeout; failures
do not trigger a slideshow fallback. No paid services or publishing.

The desired acceptance benchmark is a human-reviewed 5–10 second clip.
Technical pipeline tests and rendered motion receipts do not guarantee
professional video quality. Review the direction, subject motion, cut,
texture, noise, factual representation, and narration relevance before
approving the clip. Keep this candidate separate from main if the output
is not yet approved.
