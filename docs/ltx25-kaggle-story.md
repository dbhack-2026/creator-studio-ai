# LTX-2.5 Kaggle continuity candidate

The user visually approved the private lighthouse benchmark on 2026-12-28.
The Kaggle run produced 1280x768 H.264, 49 frames at 24 fps (2.041667 seconds),
948,130 bytes, SHA-256 `9785f65ff4399207d9e239c1fbe602cfb5f82bcd7aa19806d26f678ca5ac9364`.
End-to-end render with runtime startup was 386.66 s on one Tesla T4 with host
offload; the second T4 was not used. The official 22B distilled INT8 model,
Gemma encoder, conv video VAE, audio VAE and 2x latent upscaler are pinned in
`creator_studio.ltx25_story`. The actual video bytes remain in the notebook
output; the agent could not retrieve them. This is one approved shot, not
proof of story continuity or a general quality guarantee.

## Next connected-shot implementation

The existing creative direction JSON drives the new operator-local bundle
builder. For the validated landscape configuration, use only two-second
motion-required scenes and the same shared style/character/wardrobe/lighting
description across the sequence. No 5s or portrait configuration is promoted.
Start with a reviewed native-resolution image:

    python -m creator_studio.ltx25_story direction.json scene-1 shot-1 --keyframe anchor.png

The bundle contains a content-addressed PNG, graph.json (the same 33-node
ComfyUI two-stage API topology used in the successful benchmark), and job.json
with the immutable direction/anchor/graph controls. Copy the PNG to the
trusted ComfyUI input folder and submit graph.json to the already-installed
local ComfyUI runtime using its normal prompt submission interface. Use the
pinned official weights and runtime, the flags from PROFILE, and the same
offline single-T4 mode as the benchmark. No hosted service is invoked by this
module; the worker still needs an explicit authorized Kaggle notebook run.
Save the actual MP4 privately before stopping the ephemeral session.
Watch the clip and explicitly attest the reviewed MP4 SHA-256:

    python -m creator_studio.ltx25_story direction.json scene-2 shot-2 \
        --predecessor shot-1 --reviewed-video shot-1.mp4 --reviewed-sha256 EXACT_SHA256 --seed 43

The handoff independently checks the file SHA, decoded 49-frame count, rate,
dimensions and absence of rotation, then decodes frame index 48 at native
geometry. It uses that exact frame as the incoming anchor, preserving the
outgoing state without resizing. Only the immediately preceding shot from the
same direction can be continued. Review the outgoing and incoming clips for
identity, continuity, motion and artifacts; a matching anchor alone is not
proof. The operator attests that the supplied predecessor belongs to the
previous job; hashes ensure integrity, not provider identity. New clips
remain pending visual approval, and no automated publication is introduced.

Existing generative-shot external intake, quality diagnostics, and
scene-direction assembly remain unchanged. The candidate bundles can be used
to generate footage then imported through the existing reviewed external
asset route; automatic receipt-to-assembly integration and a live connected
pair run are still pending. No paid compute, credentials, binary media or
weights in Git. A 30-minute run cap and free-only execution remain operator
constraints. Five-second generation and multi-GPU are future benchmarks.

The new tests use a locally encoded 49-frame synthetic MP4 with a different
last frame, proving exact frame selection, hash and sequence validation,
graph parameters, and cloud/untested duration rejection. They do not prove
real LTX continuity or performance.
