# Native story production (CPU-first)
 
The existing native 49-frame/24 fps graph, model revision, and runtime flags are unchanged. The 48 displayed frames form a two-second edit; the final decoded frame is reserved for continuation. Chapters use intentional cuts and require independently reviewed opening keyframes.

Run the sample plan with the actual observed free GPU quota in seconds:

    python -m creator_studio.ltx25_production examples/last_signal_pilot.json --free-seconds 88800

The sample is an authored 30-second story (15 beats, three chapters), not generated footage. The example quota is illustrative; refresh before every allocation. Each beat must specify the opening state, a different observable ending state, and evidence of completion. Narration is provisionally limited to five words per beat, not a measured audio duration. The output includes a conservative cold-allocation estimate and never authorizes rendering.

For each chapter, use `ltx25_production.resume(direction, [], destination, keyframe=reviewed_opening_image)` to package the initial shot. Import each returned clip with the existing `ltx25_intake.import_worker_result`. After reviewing the actual moving footage, record a separate visual and action judgment with `ltx25_production.attest`. Keep the returned review locally alongside the technical receipt. Pass the ordered (bundle, receipt, review) prefix to `resume` to prepare only the next shot. A failed action or technical inspection holds the chain; no automatic retry, stock substitute, or recreation of approved footage. Reviews are operator attestations, not independent semantic proof.

Optional runtime cache: `kaggle_ltx25_restore --weight-cache /kaggle/input/<authorized-existing-cache>` with the existing restore arguments. It accepts only a complete already-mounted cache and verifies all files against pinned authorized upstream metadata. Missing, changed or symlinked files fail closed, without a weight download fallback. This does not create or upload a Kaggle dataset or establish redistribution rights. The live CPU cache integrity read took 310.7 seconds; plan conservatively for 720 seconds including runtime setup until an actual GPU cold-start measurement is available. An existing runtime with different model symlinks must be inspected, not silently changed.

Chapter-cut review, natural-voice recording, and actual end-to-end production output are still pending. Do not call the pilot publication-ready. Do not start an allocation merely to run CPU tests.

## Native narration and final assembly

Prepare one natural-voice WAV for each beat using an available, authorized voice workflow. Do not download a voice model or start GPU merely to check timing. Set `CREATOR_NARRATION_ROOT` and `CREATOR_VIDEO_ROOT` to private local stores. Supply a JSON object mapping every scene ID to its WAV path:

    python -m creator_studio.ltx25_assembly stage examples/last_signal_pilot.json recordings.json narration-assets.json
    python -m creator_studio.ltx25_assembly preflight examples/last_signal_pilot.json narration-assets.json

Preflight measures every recording; a line over two seconds fails before video generation. Shorter speech is padded with silence, not stretched, speed-shifted, or clipped. Recordings are content-addressed; an identical recording cannot be assigned to differing lines. The transcript and actual speech still need human listening review (no speech recognition is claimed).

After every chapter has passed technical, visual, and action review, supply `reviews.json`: an outer array with one element per chapter in story order; each element is an ordered list of triples `[bundle_path, receipt_path, operator_review_object]`.

    python -m creator_studio.ltx25_assembly assemble examples/last_signal_pilot.json narration-assets.json reviews.json private-draft.mp4

The CPU editor checks the complete reviewed chain, rejects duplicate footage across chapters, crops the native 1280×768 profile to 1280×720 without upscaling, displays exactly 48 frames per shot at 24 fps, and reserves frame 48 (zero-indexed) only for continuation. Each beat is 96,000 samples at 48 kHz. The single PCM narration track is mastered and AAC-encoded once, with measured loudness, presentation timestamps, frame count and audio duration verified before the private MP4 appears. No source audio, automatic music, caption burn-in, or publishing is performed. Chapter cuts remain subject to final editorial review. `assemble_chapter` also supports a private completed chapter draft, but not a partial unapproved chain.

Actual voice generation and editorial listening remain separate from this timing check. A sample narration recording is not included; no Kokoro model installation is made by this module. No full production pilot has yet been rendered.

## Sequential automation and publishing boundary (2026-12-29)

Manual production of *The Last Signal* validated an actual rendered story and an
edited final film, not unattended automation. The polished 16:9 upload is now
public on Story Atlas with required synthetic-content disclosure. The manual
polish shortened narration gaps, overlapped ambience, and corrected the
strongest observed brightness flash. Those bespoke edit decisions have not yet
been generalized by this native assembly module.

`creator_studio.ltx25_supervisor.decide` is a CPU-only next-action controller.
Persist the story, reviewed prefixes and provider job IDs in a private,
transactional manifest (adapter still to implement); ask for one next action
after each result. The controller delegates accepted-prefix verification to
the existing production gate and rejects later chapters before preceding
chapters complete. It requests an opening keyframe when needed, refuses to
prepare a cold shot without a fresh (<=300s) observed quota and confirmed
stopped provider session, reserves the existing cold-setup/render/preservation
budget, and holds or monitors an existing job instead of submitting another.
A decision is not permission to launch a GPU. Record submission intent before
calling a provider, and reconcile an uncertain response before any retry.

`release_decision` binds visual, audio, narrative continuity and commercial
rights attestations and explicit approval to SHA-256 of a private final MP4.
It only requests publication metadata review; it cannot execute an upload
or make anything public. The publishing adapter must verify exact channel,
title, description, file digest, audience/rights, disclosure and privacy,
use an official authorized API, upload privately, confirm processing,
and require explicit public-release approval for that exact video. Never
reuse approval from a previous film. No tokens, uploads or quota changes in CI.

Next implementation order:
1. Durable transactional job store and adapter contract for director handoffs;
   separate story-level narration and real decoded review from fixed slots.
2. Official Kaggle CLI private notebook submission/status/output adapter,
   after checking current account quota, actual runtime compatibility and
   private data transfer. An unavailable quota/status API blocks unattended
   submission. Retain manual operation as fallback, not browser polling in
   hourly jobs.
3. Reusable scene-aware audio continuity, flicker correction and native
   vertical profile benchmark (preserve proven landscape graph until a
   distinct vertical quality benchmark passes).
4. Private YouTube Data API upload and status reconciliation using
   least-privilege OAuth; never store credentials in Git.
5. Explicit publication approval and receipt; same provider ID on retries,
   no duplicate videos. Track real audience metrics to inform topics.

No new GPU invocation or public upload is performed by the new module.
