# Native story production (CPU-first)
 
The existing native 49-frame/24 fps graph, model revision, and runtime flags are unchanged. The 48 displayed frames form a two-second edit; the final decoded frame is reserved for continuation. Chapters use intentional cuts and require independently reviewed opening keyframes.

Run the sample plan with the actual observed free GPU quota in seconds:

    python -m creator_studio.ltx25_production examples/last_signal_pilot.json --free-seconds 88800

The sample is an authored 30-second story (15 beats, three chapters), not generated footage. The example quota is illustrative; refresh before every allocation. Each beat must specify the opening state, a different observable ending state, and evidence of completion. Narration is provisionally limited to five words per beat, not a measured audio duration. The output includes a conservative cold-allocation estimate and never authorizes rendering.

For each chapter, use `ltx25_production.resume(direction, [], destination, keyframe=reviewed_opening_image)` to package the initial shot. Import each returned clip with the existing `ltx25_intake.import_worker_result`. After reviewing the actual moving footage, record a separate visual and action judgment with `ltx25_production.attest`. Keep the returned review locally alongside the technical receipt. Pass the ordered (bundle, receipt, review) prefix to `resume` to prepare only the next shot. A failed action or technical inspection holds the chain; no automatic retry, stock substitute, or recreation of approved footage. Reviews are operator attestations, not independent semantic proof.

Optional runtime cache: `kaggle_ltx25_restore --weight-cache /kaggle/input/<authorized-existing-cache>` with the existing restore arguments. It accepts only a complete already-mounted cache and verifies all files against pinned authorized upstream metadata. Missing, changed or symlinked files fail closed, without a weight download fallback. This does not create or upload a Kaggle dataset or establish redistribution rights. Keep the conservative 480-second setup budget until real cache timing is measured. An existing runtime with different model symlinks must be inspected, not silently changed.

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
