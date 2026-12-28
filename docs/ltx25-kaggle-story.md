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

## GitHub-to-Kaggle worker (single codebase)

The notebook must not maintain its own model graph or generation logic. The
repository now supplies `creator_studio.kaggle_ltx25`, which runs the exact
existing 33-node `ltx25_story.graph` without changing model, conditioning,
seed, sampling, VAE, precision flags, native geometry or frame count.
It is an explicit operator-local worker, **not** a hosted GPU provisioner.

In the existing private Kaggle notebook, before allocating/restarting a GPU,
select the exact approved full candidate commit and ensure the public repo
can be fetched using Kaggle's previously approved internet setting. Use a
new checkout on the notebook's ephemeral workspace (no credentials needed):

    git clone --no-checkout https://github.com/dbhack-2026/creator-studio-ai.git /tmp/creator-studio-ai
    git -C /tmp/creator-studio-ai checkout --detach FULL_APPROVED_COMMIT

Run subsequent commands from that checkout with the existing ComfyUI Python
environment (Pillow, ffmpeg/ffprobe, Git are required). The exact ComfyUI
revision and the five approved cached weight files must already be installed
in the expected standard model folders under the trusted ComfyUI checkout.
Missing or dirty revisions, missing files, unknown quota, wrong GPU and an
occupied worker port fail closed. The worker does not install/download models,
create an accelerator session or use an external API. The pinned model revision
is an explicit operator attestation; names/file presence are checked, not the
upstream weight SHA-256. Retain existing license/rights checks.

Prepare a `ltx25_story` shot bundle on the CPU side and transfer it privately
using an already authorized source/destination. Do not commit the keyframe,
job or footage to the public repository. The notebook operator records the
actual Kaggle allocation start (Unix epoch seconds) and current free GPU
seconds remaining from the UI. Do not substitute a guessed value; refresh
quota on each invocation. Explicitly confirm the session fits the remaining
30-minute experiment cap including setup/idle time and the 120-second
preservation buffer before execution:

    python -m creator_studio.kaggle_ltx25 preflight /private/shot /tmp/ComfyUI \
      --code-sha FULL_APPROVED_COMMIT --model-revision 69ecadd4932572caf956135d41cbcdbd697aa442 \
      --session-started ACTUAL_ALLOCATION_EPOCH --remaining-seconds OBSERVED_FREE_SECONDS

When free quota and preflight permit, replace `preflight` with `execute` and
add `--destination /kaggle/working/creator-shot-NEW`. The worker pins CUDA to
GPU 0, starts only its own loopback ComfyUI process, submits the approved graph
once, enforces the remaining time cap, stops its own runtime on completion or
failure, checks exactly 49 native frames and preserves `clip.mp4`,
`render-receipt.json` and private logs. That does **not** terminate Kaggle's
allocated notebook session: download/verify the result privately, then stop
that session promptly and check actual quota debit. No automatic retry, paid
fallback, public artifact or publication. One shot per invocation initially;
review the previous shot before generating the next one. Avoid re-downloading
weights or keeping an idle accelerator live for convenience.

Transfer the original clip and its receipt via the existing authorized private
handoff (no media in Git). On the CPU side:

    python -m creator_studio.ltx25_intake import-worker direction.json shot-1 returned-run receipt-1.json --expected-code-sha FULL_APPROVED_COMMIT

The import verifies code, graph, job and actual MP4 digest before independent
native intake and existing chain validation. An integrity receipt is not an
authenticated runtime/provider certificate or editorial approval. GitHub
Actions may handle CPU verification and later assembly within allowed limits;
private automatic cross-provider file transfer and actual notebook adoption
are not implemented by this CLI. No extra storage or security credentials
are provisioned. Validate live execution and compare actual moving footage
with the previously approved benchmark before increasing production duration
or making a quality claim. Horizontal-to-vertical cropping remains separately
reviewed and subject to the native crop floor.

CPU regression uses a real loopback HTTP test server and an independently
encoded native 49-frame synthetic MP4. It verifies exact prompt graph payload,
unchanged flags, device selection, clean pinned Git checks, budget refusal,
existing destination refusal, receipt-bound return and tamper rejection.
The simulated runtime is not LTX-2.5 and its output is not an artistic demo.

Validation checkpoint: previous candidate `bfc92861391f1aa6ddcd56e1a75201c2bfc573c7`
passed Storage-free CI 52218321576 and Documentary preview 52218321487.
The new focused worker regression passed all three tests (2.366s final
run), including real loopback graph payload and unchanged MP4 bytes from the
simulated runtime. `ltx25_story.py` was byte-for-byte identical to that
candidate's approved profile source. No live GPU was started; existing Kaggle
notebook inspection timed out. Full live adoption and editorial equality
with the approved benchmark remain unverified.

## Verified live-notebook parity correction (2026-12-28)

The existing Kaggle draft was inspected without starting the session. The
original notebook remains saved, with the successful 386.66s render output
(1280x768, 24fps, 49 frames, H.264/AAC) and the full generation cell intact.
The benchmark used the pinned runtime virtualenv at
`/tmp/creator-ltx25-runtime/venv_no_ensurepip/bin/python` and ComfyUI at
`/tmp/creator-ltx25-runtime/ComfyUI`. The draft session was explicitly off;
actual remaining quota was not verified in this inspection. Do not use Run All
because it includes earlier failed CogVideoX diagnostics and model downloads.

The real benchmark used `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`,
`--disable-auto-launch`, `/api/prompt` with a client UUID, and `/api/history`.
The GitHub worker now matches these observed settings; it records the runtime
environment/flags in its receipt and rejects settings-drift receipts. Port
8191 and explicit private output/temp directories remain deliberate isolation
choices, not inference changes. No node/weights/precision/sampler changes.

For a true controlled comparison, use the exact original reference image
`creator_keeper_keyframe.png` (SHA256
`3aae506d145fc16dc931d6a25aa1af1be642ca4f356053d583eae88278cc07d6`)
and initial scene in the private direction JSON. The original benchmark
embedded LoadImage checksum was
`4130d65284d27a9fdda7e812b038cd254ac4caf857038c06c86dc2f00bd84ec3`.
Require that exact normalized anchor digest before spending GPU quota; if
PNG encoder differences change bytes, review the pixel equivalence before
proceeding rather than suppressing the mismatch. Use seed 42 and pass the
literal successful benchmark prompt with `--exact-prompt`:

> A continuous cinematic tracking shot of a weathered fictional lighthouse keeper wearing a dark waxed raincoat on a wet stone coastal walkway at blue-gray twilight. The keeper turns toward the lighthouse, shifts his weight, and takes natural steps with coordinated arm swing and clothing motion. Wind and rain interact with his coat, storm waves roll behind him and wet stones reflect a distant warm lamp. Stable identity, realistic physics, consistent lighting, crisp detail, no grain, no text or logos. Only natural wind and waves, no music.

`python -m creator_studio.ltx25_story` (positional direction scene destination)
accepts `--exact-prompt` and `--expected-anchor-sha` for an initial comparison
shot. The explicit prompt is included in the job hash; continuation shots
retain the directed continuity prompt. Run the worker using the benchmark
virtualenv Python from the pinned GitHub checkout, not the system Python.
The runtime setup cells and approved fallback remain in the existing notebook;
do not replace them or change its visibility. After verifying a safe private
backup, store only a thin pinned-checkout/worker invocation in Kaggle. No GPU
started, no new generated media, no live parity claim in this checkpoint.
Previous candidate documentary preview 52221114631 passed; storage-free CI
52221114602 was cancelled, not a successful full build.

## Pinned notebook template and CPU-only inspection

Both checks for candidate `274dbabdeff183a313ab7136e3ce3ba5623cad15`
passed: Storage-free CI 52225957503 and Documentary preview 52225957518.
The version-controlled template at `notebooks/kaggle_ltx25_worker.ipynb`
contains only checkout/inspection/worker glue, no duplicate model graph or
weights. Import as a separate private notebook or copy the cells after
preserving the existing approved notebook. Do not overwrite the fallback.
Enter the full reviewed candidate SHA (never a moving branch), transfer a
private prepared bundle, and run the first two code cells on CPU:

    python -m creator_studio.kaggle_ltx25 inspect /private/shot --code-sha FULL_APPROVED_COMMIT

The command validates the checked-out revision, normalized anchor and graph
against the bundle and returns exact job/graph digests. It does not probe
CUDA, require cached weights, contact ComfyUI, or assume a free quota. It
does not prove runtime readiness. This check is distinct from the existing
live preflight and does not weaken its runtime, weight or budget controls.

GPU execution is disabled by default in the template. In an explicitly
authorized free GPU session, re-run the CPU inspection and use fresh quota
and actual allocation start. The execution cell rechecks the same job and
requires the original runtime path, and refuses a previously used output
directory. It cannot restore a lost ephemeral runtime or retrieve private
inputs. Preserve the clip and receipt promptly and stop the GPU session.
The original successful graph, model and precision settings are unchanged.
No video is generated by the template's default cells.

## Reuse a reviewed opening shot without re-rendering (2026-12-28)

The user supplied and approved the original native Kaggle MP4
(`9785f65ff4399207d9e239c1fbe602cfb5f82bcd7aa19806d26f678ca5ac9364`).
The pinned notebook checkout at `8295df179a486c1d2d1d4c4c14e491c5cef700e1`
passed both CI workflows and live CPU inspection against the original private
dataset. The resulting first graph digest was
`ed4e36c98fa16998ef61280d1833b70730c31d558f38145dba198b2413fc5e15`.
The original MP4 and notebook were saved privately; the CPU session was
stopped. No fresh GPU-generated parity clip has been produced.

An approved single-shot direction can now be extended into a longer
directed story without generating the opening again:

    python -m creator_studio.ltx25_continuation original-direction.json original-shot \
      expanded-direction.json reviewed-native.mp4 next-story \
      --reviewed-sha256 APPROVED_MP4_SHA --next-seed 43

This creates an immutable new initial bundle with the original prompt, seed,
anchor and graph, but a new direction/job identity. Only a single-scene
direction may be expanded; title, style, format and original first beat must
remain identical, and all new beats must match the supported two-second
landscape profile. The next job uses actual decoded frame 48 of the reviewed
MP4. The original bundle and media are not modified. Old worker receipts
must not be attributed to the rebound job; independently import the native
opening using `ltx25_intake import-result` against the new direction and
rebound first bundle. The extension receipt records both job identities,
source hash and new anchor; it is not a provider attestation or promotion
of generated footage. Use the existing worker for shot-2, and only after
its editorial review prepare shot-3 from its actual tail.

Validation: all three new CPU tests passed (19.265 s), including exact
decoded tail, prompt/seed/graph preservation, direction change rejection,
invalid video SHA refusal and cleanup on failure. A real private three-beat
lighthouse sequence was prepared from the approved opening. The first shot
passed native/crop intake with no blocking findings, grid or exposure
flags; the pending next job's exact tail anchor digest is
`0ffc124bf6b2f6781ca6a16f13f4e3ce01e1c12c99d5b8cc1d4d5ae5c2a2200c`.
The second and third moving shots have not been generated. No GPU used in
this milestone, no media committed, no publication. The saved private
bundle does not duplicate the separately preserved source video.

## Private continuation input staging and quota gate

Previous continuation candidate `106b22a2bc7f7b26e1788fd0feae522fa33a16f5`
passed Storage-free CI 52237184094 and Documentary preview 52237184135.

The private ZIP can now be staged without extracting unrelated story assets.
Record the full ZIP digest, expected job digest, expected anchor digest and
exact relative path of the shot ahead of time. CPU-only:

    python -m creator_studio.kaggle_ltx25_prepare stage /private/story.zip shot-2 /tmp/creator-next \
        --archive-sha EXACT_ZIP_SHA --job-sha EXACT_JOB_SHA --anchor-sha EXACT_ANCHOR_SHA

Only job.json, graph.json and the content-addressed PNG are copied. The tool
checks the complete ZIP digest, bounds archive/member sizes, rejects
duplicate/traversal/symlink entries, independently validates the existing
graph/profile and job/anchor identity, and rolls back its own output on
failure. It never overwrites an existing destination. If Kaggle already
unpacked the dataset, point the notebook at the exact bundle directory
instead and supply the same expected job and anchor hashes. No GPU needed.

The session planning command is read-only and makes no provider calls:

    python -m creator_studio.kaggle_ltx25_prepare plan \
        --session-started ACTUAL_ALLOCATION_EPOCH \
        --quota-observed-at QUOTA_OBSERVATION_EPOCH \
        --remaining-seconds OBSERVED_FREE_SECONDS --cold --setup-seconds 360

The 360-second minimum cold allowance is a conservative planning assumption
(not a measured full installation time); increase it if setup is expected
to take longer. The planner charges elapsed time since the quota observation,
enforces the existing 30-minute session cap, rounds up the observed 386.66 s
render to 387 s, and retains the existing 120 s preservation/stop reserve.
For example, the minimum illustrative cold plan needs 867 s (14m 27s);
warm planning needs 507 s (8m 27s). Insufficient budget exits nonzero.
Use warm planning only when the pinned runtime is already present. A plan
that fits is not runtime readiness, proof of available Kaggle quota, or an
instruction to start a session. Monitor live quota and stop promptly.
The notebook now gates the explicit render cell on the observed quota
timestamp and independently verifies the pinned input. It remains disabled
by default. Actual model/runtime restoration and live continuation render
are still pending; never Run All or automatically retry. No graph or
quality settings have changed.

Local validation: five new CPU tests passed; all notebook code cells compile.
The actual private continuation ZIP was staged successfully using the known
shot-2 job and anchor digests; only its three required files were copied.
No GPU allocation, model download, or video generation was attempted.

## Bounded pinned cold recovery

Both checks for `93b5759f4caacd08ff74e81227788ea1e0ef02ad` passed
(Storage-free CI 52267113776 and Documentary preview 52267113750).
The private continuation dataset exists and was attached to the original
notebook while its session was stopped.

`creator_studio.kaggle_ltx25_restore` restores only the exact official
ComfyUI commit and model revision already used by the approved benchmark.
It checks the observed Kaggle Python 3.13 / PyTorch 2.11.0+cu130 base,
pins the observed newly installed package versions and the recorded key
inherited versions, checks adequate scratch disk before network work,
and uses the original venv-without-ensurepip setup. It verifies all five
model lengths (39,689,918,812 bytes total) against the recorded benchmark
and SHA-256 against the pinned Hugging Face LFS metadata. Valid cached
files are reused; full-size mismatching files fail closed. The HF_TOKEN
is requested only inside the bounded Kaggle child and never emitted.
No custom nodes, paid API, remote ComfyUI, GPU provisioning or publication.
Some unrecorded transitive/system package versions remain unconstrained;
this is not a complete historical environment lock.

An explicit cold restore requires at least a 480-second setup allowance,
plus 387 seconds for render and 120 seconds to preserve/stop: an
illustrative minimum of 987 seconds (16m 27s) from fresh quota and the
30-minute session cap. The 480-second allowance is a conservative
planning assumption, not a measured recovery duration; downloads alone
took 195.8 seconds in the original benchmark. Every setup child is
bounded by a shared monotonic deadline and killed as a process group
on timeout/interruption. Failure stops the workflow rather than retrying.
The operator still must stop the Kaggle allocation and check live debit.
The worker independently rechecks the elapsed quota and pinned input
before rendering. Do not start a render without time for safe monitoring.

In the pinned notebook template, use the existing CPU checkout and
inspection cells for the private shot-2 bundle. Only after verifying
actual quota and session start, set both ALLOW_RENDER and ALLOW_RESTORE
to True if cold; leave ALLOW_RESTORE False for a verified warm runtime.
The one-shot cell checks for existing output before setup, verifies quota,
runs bounded recovery only on explicit opt-in, then invokes the existing
worker once with the remaining time. Both flags default to False.
Leave the original approved notebook and video unchanged.

Local validation: all 14 Kaggle-focused tests passed, including six new
recovery tests covering pinned manifest, insufficient quota, child timeout,
mocked official metadata/download integrity, cache reuse and corruption.
The notebook cells compile. Remote downloads, package installation,
runtime recovery and actual second-shot video inference have not been
executed in this checkpoint. No new model/graph/precision settings,
GPU allocation or video artifact.
