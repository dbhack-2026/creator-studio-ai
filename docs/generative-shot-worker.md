# Generative shot worker (candidate, not a validated GPU render)

The user-approved 8s MiniMax H3 experiment is the visual quality benchmark:
two native 1344x768, 24 fps source shots, composed at 1920x1080/30 fps; 48
existing credits consumed. Neither the clip nor private inputs are stored in
Git. The character, raincoat, wet stone, ocean and lighting are significantly
more convincing than the previous CPU procedural render. Full-body walking
and exact camera/action directions were not achieved; sound quality was not
independently verified.

## Goal

Keep the existing director, narration, selective shot approval, and assembly.
Replace the artificial motion implementation with actual video whenever a
directed shot requires natural action. No paid endpoint, cloud provisioning,
API keys, public artifact or upload to YouTube is added.

A local operator packages one motion-required scene and one reviewed
keyframe into a bounded, content-hashed 720p bundle:

    python -m creator_studio.generative_shot package direction.json scene-id keyframe.png shot-job

Each job requests a native 1280x720 (or 720x1280) clip, 24fps, 2–8s, a fixed
seed and a model-compatible frame count (8n+1), with a continuous-action
prompt and style. Separate longer narration into shots rather than looping.
The manifest identifies the entire direction and exact keyframe.
Do not use the same shot to satisfy unrelated scenes.

### GPU candidate

The worker constructs the documented upstream LTX-Video 0.9.8 2B distilled
image-to-video CLI for an operator-provided, trusted installed checkout and
its Python environment. It uses only already-cached weights, no network
API or provider invocation, no retry, and a 30 minute process timeout.
It checks CUDA, native BF16 and >=12 GiB GPU memory as a conservative
**local policy**, not an upstream memory guarantee. Actual 720p fit and
visual quality are unknown. Use a suitable GPU you already have permission
to use; do not automatically allocate paid compute.

    python -m creator_studio.generative_shot run shot-job /path/to/LTX-Video --python /path/to/venv/bin/python

The runner refuses this CPU-only workspace (missing CUDA PyTorch). Official
LTX installation and caching are operator-controlled and not performed by
the platform. The upstream project recommends ComfyUI for best quality;
the CLI may perform worse. Review the open-weights license and relevant
use restrictions before testing or commercial use:
https://huggingface.co/Lightricks/LTX-Video/blob/main/LTX-Video-Open-Weights-License-0.X.txt
Upstream CLI and supported model configuration:
https://github.com/Lightricks/LTX-Video
https://github.com/Lightricks/LTX-Video/blob/main/ltx_video/inference.py

GPU candidate alternatives: Wan2.2 TI2V-5B 720p, whose documented single
GPU recipe requires at least 24 GB VRAM:
https://github.com/Wan-Video/Wan2.2
Free Colab GPUs have variable capacity and limits; do not treat the service
as an unattended production worker or circumvent its notebook policies.
https://research.google.com/colaboratory/faq.html
No sustainable free compatible GPU has been verified.

### Accept a returned or externally made MP4

For operator-attested authorized AI footage from another source:

    export CREATOR_VIDEO_ROOT=/private/creator/videos
    python -m creator_studio.generative_shot import-external shot-job source.mp4 receipt.json
    python -m creator_studio.generative_shot binding direction.json shot-job receipt.json

The receipt includes source hash, scene and job identity, native resolution,
grain diagnostic and a motion proxy; duration, native crop floor and
insufficient motion are fail-closed. Only the binding is passed into the
existing scene-direction compile/orchestrator. A changed direction or source
cannot be reused through this exact binding helper. Source/provenance are
operator attestations, not provider certificates. An operator can intentionally
replace a local manifest; hashes are for integrity, not authentication.
A valid receipt is **not** editorial approval or evidence of natural motion.
No source audio is reused by the existing provided-video rendering route.

## Actual benchmark intake

The real approved MiniMax scene 1 was packaged with its keyframe and passed
through this external intake: 1344x768 @ 24fps, selected 4s; 3.5s localized
motion candidate, no grain flag, no resolution blocker, awaiting visual
review. This did not spend additional credits. It was not LTX output.
The actual GPU renderer remains unexecuted; a CPU unit test cannot validate it.
First GPU milestone: run one same-shot test, inspect directly beside the
MiniMax benchmark, then test a second shot for identity/lighting continuity.
Only then build the first original 30–60s YouTube pilot; no publishing without
explicit approval.

## Periodic decoder corruption guard

A 2026-12-27 Kaggle CogVideoX-5B-I2V FP16 experiment on a Tesla T4 produced
33 decodable frames at 720x480/8fps, but severe pervasive coloured grid
artifacts made it visually unusable. Technical decodability and large
mean frame differences were not evidence of valid motion. The clip was
not approved. A separate 384x256 reference-latent reconstruction produced
clean FP32 and FP16 outputs (36.79 and 36.78 dB PSNR); thus FP16 decoding
alone is not an established cause. The actual corrupted output remains outside Git. Its decoded bytes were
inspected in the private Kaggle notebook: v1 missed all three samples
(phase amplitude 6.605–7.402, coherent tile fraction 0.35–0.40). The v2
signal retains the strong cutoff and adds repeated moderate evidence:
all three real corrupted samples were flagged as suspect and the file
was classified as a grid candidate. The original clean keyframe was not
flagged (amplitude 0.011, support 0). This is single-example calibration,
not a validated universal detector.

Generated-video intake now probes three native RGB frames for phase-locked
high-frequency luminance/chroma patterns across distributed tiles. A
pervasive periodic grid candidate, uncertain signal or missing evidence fails closed before
asset staging, and old receipts must be re-imported to acquire this evidence.
The signal may flag real repetitive textures or miss some corruption; it is
not an editorial score or proof of quality. Synthetic H.264 clean, localized pattern, strong grid and moderate grid
fixtures exercise the mechanism. A single moderate observation is held for
review; two or more are a grid candidate. At that stage, only v2 receipts could be bound. No new GPU service or paid API.

A second T4 CogVideoX trial with FP32 tiled decoding and default scheduler
still showed severe grid corruption in 9 frames at 720x480/8fps. V2 missed
all sampled frames; therefore clean proxy evidence is not visual approval.
V3 adds phase-independent local periodicity: the same period explaining
substantial residual energy in at least 60% of sampled tiles is suspect,
even if the tile phases cancel globally. Old v1/v2 receipts cannot bind.
The H.264 regression includes alternating tile phases and retains clean,
localized, moderate and coherent corruption checks. This is a synthetic
regression, not a measured detection result on the second real video;
the real output must be re-tested if its bytes are available. Real periodic
textures can be held for review, and other corruption can still pass.
No candidate may be promoted based on this proxy alone.

The next GPU experiment must be bounded and independently visual-reviewed.
T4 has no native BF16; do not relax the upstream LTX worker's BF16 requirement.
Preflight alternate checkpoint revision, precision, license/gating, disk
and source-keyframe identity before downloading weights. An FP16-capable
alternative is a separate research benchmark, not a production endorsement.

Kaggle preflight verified the exact benchmark keyframe SHA-256 and public
checkpoint metadata: Lightricks/LTX-Video revision
8984fa25007f376c1a299016d0957a37a2f797bb (2B distilled checkpoint about
5.91 GiB; native BF16 unavailable on T4), and SVD-XT revision
9e43909513c6714f1bc78bcb44d96e733cd242aa (FP16 component files about
4.2 GiB). The bounded SVD-XT research run was launched at 1024x576,
25 frames, 20 inference steps with CPU offload. Its output is not yet
verified, below production intake resolution, and commercial suitability
is not established. Do not promote or publish its footage.


## Adjacent-shot continuity review

Before assembling adjacent generated scenes, build a private visual review:

    python -m creator_studio.shot_transition direction.json first-job first-result.json second-job second-result.json transition-review

The two jobs must correspond to consecutive scene IDs in the current
direction, in narrative order. Each receipt must pass the current binding
check, reference distinct SHA-256-pinned generated footage, and cover the
directed interval. The worker independently decodes the first, middle and
last usable frames of both clips and compares them with the exact reviewed
keyframes. The contact sheet places outgoing end and incoming start together
above the other evidence. The JSON report binds both jobs, both source
hashes and the contact sheet hash, and describes boundary/anchor pixel
differences without claiming a semantic match. A large difference can be
intentional for a camera cut; low difference can still hide identity drift.

The output remains awaiting visual review. Inspect identity, wardrobe, props,
spatial/causal progression, lighting and temporal artifacts; the still sheet
does not replace watching both moving clips. Invalid or tampered receipts,
reversed order, missing decoded evidence and reused footage fail closed;
no partial review remains. This is an opt-in editorial tool, not an automated
approval or production promotion rule. It incurs no GPU usage or paid API calls.

## T4 connected-shot research and tonal drift

A bounded SVD-XT run on 2026-12-27 uses the verified original benchmark
keyframe, FP16 component weights, CPU offload, 512x288, 14 frames at 7 fps,
8 inference steps, seeds 77 and 78. The second shot conditions on the final
generated frame of the first, and each is saved independently. This is a
private low-resolution research comparison, not an eligible production asset.
The downloaded first MP4 decoded as 14 frames over 2 seconds; native grid
v3 did not flag any of its three samples. Visually, however, the contrast
increases progressively and the last frame shows a pronounced brightness jump.
The new decoded luma quantile diagnostic measured median range 40, contrast
span range 36 and maximum adjacent median change 40 (8-bit values). The
receipt now records these findings for editorial review. This proxy is not
an approval gate: real changes in exposure, camera position or lighting may
legitimately trigger it. The prior lighthouse sample's first two shots also
passed the existing technical intake and transition sheet review as a
post-hoc baseline; extracted starting frames were not original model
conditioning anchors. The boundary RGB MAD was 69.968; it does not establish
semantic discontinuity or identity by itself.
