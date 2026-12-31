# Hugging Face ZeroGPU evaluation candidate

The model publisher's Space (Lightricks/LTX-2.5) uses a different Diffusers
implementation, weight pack and upsampler than our pinned ComfyUI LTX worker.
The new adapter deliberately advertises production_eligible=False and does not
register it as an equivalent production provider. The Space's source describes
the standard 24 fps / 49-frame two-second image-to-video path, a size=xlarge GPU
request and duration estimate. Explicit width/height are passed to the API;
the regular UI may choose different dimensions when an image is uploaded.

References checked on 2026-12-31:
- https://huggingface.co/spaces/Lightricks/LTX-2.5
- https://huggingface.co/spaces/Lightricks/LTX-2.5/raw/main/app.py
- https://huggingface.co/spaces/Lightricks/LTX-2.5/agents.md
- https://huggingface.co/docs/hub/spaces-zerogpu
- https://huggingface.co/docs/hub/spaces-api-endpoints

Use a read-only local plan first:
    python -m creator_studio.hf_zerogpu plan /path/to/verified-opening-bundle

The real Midnight Ice Cream Heist opening bundle was validated locally using
the pinned bundle loader: 1280x768, 24 fps, 49 frames; estimated request 70 GPU
seconds, 140 quota-seconds (xlarge multiplier 2), plus 30 seconds buffer = 170.
The free account tier advertises 300 quota-seconds per day. This is an
estimate of admission/consumption, NOT a measured benchmark nor confirmation
of any individual account quota. No account token was configured in the test
environment, so actual endpoint schema and GPU allocation were not exercised.

When an authorized HF_TOKEN is configured in the runtime's secret store, run:
    python -m creator_studio.hf_zerogpu probe

The probe only checks the expected named endpoint and shape of the API metadata.
Never put the token on the command line, log it, or include it in a checkpoint.
If the live schema differs, stop and inspect rather than guessing endpoints.

The Python submit_evaluation entrypoint is deliberately not exposed through a
default CLI. It needs an explicit image/prompt upload authorization and a
current operator-attested free-tier balance (up to 300 seconds), permission for
the evaluation and verified zero out-of-pocket billing. It sends exactly one
request using the documented Space protocol, disables randomization, automatic
duration and optional remote prompt enhancement, and persists a submission-
unknown state BEFORE the non-idempotent POST. Do not manually delete its receipt
or rerun another ledger to retry. read_event polls only the returned event ID;
result_unverified is not an accepted clip, and timeout is not cancellation.

Next gates: confirm account free quota and permitted use; verify the live API
schema and actual request time; retrieve native result under bounded file
handling, verify 1280x768/24fps/49 frames, independently review visual quality
and continuity against the established LTX reference. Only then qualify a
distinct backend profile and connect it to production routing. No paid Model
API, no purchases and no GPU request were made during this implementation.
