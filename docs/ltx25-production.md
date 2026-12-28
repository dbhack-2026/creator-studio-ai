# Native story production (CPU-first)
 
The existing native 49-frame/24 fps graph, model revision, and runtime flags are unchanged. The 48 displayed frames form a two-second edit; the final decoded frame is reserved for continuation. Chapters use intentional cuts and require independently reviewed opening keyframes.

Run the sample plan with the actual observed free GPU quota in seconds:

    python -m creator_studio.ltx25_production examples/last_signal_pilot.json --free-seconds 88800

The sample is an authored 30-second story (15 beats, three chapters), not generated footage. The example quota is illustrative; refresh before every allocation. Each beat must specify the opening state, a different observable ending state, and evidence of completion. Narration is provisionally limited to five words per beat, not a measured audio duration. The output includes a conservative cold-allocation estimate and never authorizes rendering.

For each chapter, use `ltx25_production.resume(direction, [], destination, keyframe=reviewed_opening_image)` to package the initial shot. Import each returned clip with the existing `ltx25_intake.import_worker_result`. After reviewing the actual moving footage, record a separate visual and action judgment with `ltx25_production.attest`. Keep the returned review locally alongside the technical receipt. Pass the ordered (bundle, receipt, review) prefix to `resume` to prepare only the next shot. A failed action or technical inspection holds the chain; no automatic retry, stock substitute, or recreation of approved footage. Reviews are operator attestations, not independent semantic proof.

Optional runtime cache: `kaggle_ltx25_restore --weight-cache /kaggle/input/<authorized-existing-cache>` with the existing restore arguments. It accepts only a complete already-mounted cache and verifies all files against pinned authorized upstream metadata. Missing, changed or symlinked files fail closed, without a weight download fallback. This does not create or upload a Kaggle dataset or establish redistribution rights. Keep the conservative 480-second setup budget until real cache timing is measured. An existing runtime with different model symlinks must be inspected, not silently changed.

Assembly, measured narration timing, chapter-cut review and actual end-to-end output are still pending. Do not call the pilot publication-ready. Do not start an allocation merely to run CPU tests.
