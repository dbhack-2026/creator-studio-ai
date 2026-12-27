# Motion-native shot intake (candidate)

The reference target is narrative cinematic filmmaking, not still-image warping.
User reference: https://www.youtube.com/watch?v=WWorwlR95Q4 (AI-labelled
22-minute lighthouse story; playback unavailable for independent review).

This change is a production capability, not a text-to-video model. Motion-required
director scenes now request a supplied real-motion shot. No paid generation,
network call, or auto-publish is implemented. Set `motion_required: true` on a
director scene; its binding must contain `video_asset` rather than `visual_asset`.
Existing image-directed scenes remain backward-compatible.

An operator with an original or authorized shot can stage it:

    export CREATOR_VIDEO_ROOT=/private/creator/videos
    python -m creator_studio.video_asset /path/to/authorized-shot.mp4 --origin operator_original

Use the returned content-addressed reference as the scene's `video_asset`.
The validated plan route is `provided_video`; it also works directly with Scene
Plan v1. The staging CLI is local, not an MCP arbitrary path or remote upload.
Origins are operator attestations: operator_original, authorized_footage,
ai_generated, local_3d. Source audio is discarded. The editor center-crops and
normalizes a selected 1.5–12s interval to the narration clock; no looping,
retiming, freeze padding, or image fallback. Each input is limited to 64 MiB,
1.5–30s, 12–60 fps, capped dimensions and supported video codecs.
Stored source hashes are rechecked; admission has a 512 MiB root cap.
Insufficient localized pixel motion blocks the shot; the heuristic can reject
valid slow/small movements and cannot distinguish well-animated stills from
real physical action. Actual action, realism, identity, lighting, and rights
still require independent human/video review. Never equate the proxy to quality.

## Feasibility

Local CPU orchestration, post-production, native Blender geometry and imported
authorized footage are possible at no API cost. General photorealistic text/image
to video is not yet available within the verified environment. Wan2.1's official
README reports 8.19 GB VRAM for the small T2V model and about four minutes for a
5s 480p clip on an RTX 4090. A CPU-only environment is not equivalent to that.
https://github.com/Wan-Video/Wan2.1
The Sora API was discontinued September 24, 2026, per OpenAI's help center:
https://help.openai.com/en/articles/20001152-what-to-know-about-the-sora-discontinuation
Do not assume access under a ChatGPT subscription or silently spend provider
credits. No third-party model is installed or invoked by this candidate.

The next quality milestone is a human-reviewed 5–10 second narrative shot:
stable identity, natural joint movement and object contact, coherent lighting
and shadows, continuous environment, motivated camera, aligned sound. Then test
two shots of the same character. Render and review actual MP4s, not unit-test
metrics; keep main unchanged until meaningful visual evidence is available.

## Cinematic input preflight

Run `python -m creator_studio.cinematic_preflight /path/to/shot.mp4` before
production. It checks the original pixel dimensions and the median-filter
residual of low-detail regions in three sampled native-pixel frames. It is a
bounded grain *candidate* diagnostic, not an image quality or sharpness model.
It can be fooled by texture, compression, intentional grain or already-upscaled
sources. Insufficient samples are explicitly marked unavailable. A native
crop below 720p blocks a 720p-or-higher supplied-motion render, while 360p
technical previews remain available and are flagged for review. This floor is
not a promise of Full HD detail. Actual motion, artifacts, material realism,
lighting and continuity still need human review.

The operator's rejected 640x360 five-second CPU Blender pipe sample was run
through the CLI: `blocked`, `native_resolution_below_720p`,
`high_frequency_candidate` (three 8-bit median residuals: 3, 6, 6).
Synthetic clean 720p and noisy 360p controls verify diagnostic behavior; no
private media is committed and no result is certified as professional.
