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

## Native result intake and draft connected sequence

The LTX-2.5 bundle previously had no native receipt adapter or complete-chain
validation against the staged clips. `ltx25_intake` reuses the existing
content-addressed `video_asset` storage and grid/motion/exposure intake; it
checks the original decoded 1280x768/24fps/49-frame profile before staging.
The two-second landscape edit uses the existing 1280x720 crop requirement;
frame 48 is the exact next conditioning anchor, not a freeze/loop filler.

    export CREATOR_VIDEO_ROOT=/private/creator/videos
    python -m creator_studio.ltx25_intake import-result direction.json shot-1 shot-1.mp4 receipt-1.json
    python -m creator_studio.ltx25_intake import-result direction.json shot-2 shot-2.mp4 receipt-2.json
    python -m creator_studio.ltx25_intake chain direction.json draft-chain.json shot-1 receipt-1.json shot-2 receipt-2.json

Use the complete direction's ordered bundle/receipt pairs (one per scene).
The chain checks exact job, direction and source digests, current grid
inspection and native profile; it rejects repeated or substituted sources,
wrong order, stale direction or a mismatched predecessor anchor. It
independently decodes the previous source's frame 48, compares with the
actual next bundle PNG, and measures sampled outgoing/incoming pixel
boundaries and anchor-to-head differences. Those distances are descriptive,
not proof of identity or causal continuity. The returned `bindings` field
has the existing scene-direction compile shape; pass it to
`scene_direction.compile(direction, draft_chain['bindings'])` only as draft
input for the normal review/assembly workflow. Narration duration still must
fit the actual clip; no loops or padding. `approved` is always false.

The fixture uses actual independently encoded moving 49-frame MP4s (synthetic
cart, not LTX footage) and tests native-profile rejection, stale direction,
wrong narrative order, source substitution, deduplicated staging and review
state. It does not validate the full renderer, true GPU output, commercial
rights, or artistic quality. This intake is CPU-only with no new paid or
hosted service. Note that 9:16 crop from a 1280x768 landscape source has only
432x768 effective native pixels and must not be labeled native 720p or FHD.
Vertical framing and quality need separate reviewed delivery policy; the
existing cinematic floor is not weakened. No automatic publication.

Validation on 2026-12-28 against db99e7397997fb6952a0bf1eeaa294be67ea9c45:
19 available local regression tests passed in 41.45s; final focused test
passed in 11.41s after strict receipt version and metric assertions. The
fixture's exact tail anchor matched; anchor-to-head RGB MAD = 1.255 and
sampled edit-boundary MAD = 0.741 (8-bit units). Substituting the predecessor
with another independently encoded source was rejected; the two unique
sources remained two staged files even after the alternate import. The
existing vertically assembled lighthouse sample was held as native-profile
incompatible, not misrepresented as a 49-frame LTX source. Full project
compile/render was not executed locally (partial workspace, missing requests
and other runtime modules). Prior candidate Storage-free CI 52213984171 and
Documentary preview 52213984139 succeeded. New candidate CI is pending at
commit time. No GPU or paid generation was used, no MP4 added to Git.
