# Clip quality evaluator v1

Every newly generated local [clip version](CLIP_WORKSPACE.md) now runs bounded quality checks against the encoded MP4. Each evaluation is stored as `evaluation.json` alongside its clip and binds to the scene input, video and caption hashes. An approval or assembly is blocked by a missing required evaluation, a stale evaluation or a blocking finding. Legacy versions can be explicitly evaluated.

```sh
python -m creator_studio.clip_quality evaluate --plan plan.json --workspace work --scene-id prepare --version VERSION
python -m creator_studio.clip_quality improve --plan plan.json --workspace work --scene-id prepare --max-attempts 2
```

## Evidence

- Full audio/video decode with error detection, expected codec and resolution checks.
- Near-black and quiet intervals measured across the encoded media: 80% or more is blocking. Integrated audio level below -40 LUFS or nonfinite measurement is blocking; other mastering concerns are review findings.
- Subtitle parse and timing, actual clip duration, and sampled localized pixel-change proxy. Motion proxy cannot establish purposeful motion.
- Requested media fulfillment, existing semantic admission evidence for stock, preview voice, still-photo and standalone-graphic review findings. Evidence absence is not a successful semantic match.

`blocked` means a technical/media defect; `review_required` means no blocking defect found, **not professional quality**. Pronunciation, narrative fidelity, visual appeal, pacing, copyright suitability and artistic intent require editorial review. No automatic approval is performed.

## Selective retries

The improve command checks only the requested scene. It preserves matching approved clips, and retains current reviewable candidates rather than rendering them again. If no current clip exists it renders one. It retries eligible blocking failures (missing stock media or invalid/decode failure) at most twice per invocation, within the existing retained version limits. It stops on identical encoded hashes, deterministic defects or a reached budget. It does not change the plan, search terms, providers, rights constraints, or the other scenes. Different bytes alone do not imply visual improvement. A stock failure may require an operator to change the plan or make another provider available.

A discovered problem in an approved clip does not silently erase the approval; assembly rejects known blocking findings and the operator must revise the clip. The evaluator is local only, CPU-first and uses no paid APIs, uploads or publication. CI tests include actual black/silent MP4 rejection, good clip retention and bounded no-stock retry.
