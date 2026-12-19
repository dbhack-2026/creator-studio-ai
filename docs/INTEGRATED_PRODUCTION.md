# Integrated local script-to-preview workflow

The production command connects the existing scene-plan compiler, adaptive
renderer, clip versions, quality evaluator, selective regeneration and assembler.
It does not create a parallel renderer or automatically approve clips.

```sh
python -m creator_studio.production --title "Your topic" --script script.txt \
  --workspace work/project --resolution 720 --tts kokoro
```

Use an authored/reviewed script. Offline script planning preserves the spoken
words, splits long beats, chooses an approximate visual goal using generic
English cues, and selects narration-grounded labels. This is a deterministic
baseline, not an autonomous research/writing LLM. The query includes the title
and a narration-derived phrase; the creator should refine ambiguous subjects
and settings. Stock discovery is off unless `--stock` is specified and the
existing local model/provider setup can admit footage. Without eligible media
the adaptive scene uses a basic authored graphic; this is not professional
cinematography.

The command creates a current validated `production-plan.json` and a
`production-result.json`. Existing clips are reused, failures receive bounded
attempts, current nonblocked clips are assembled in order. If any scene cannot
be selected, the result is blocked and no new preview appears. A successful
draft is `previews/ID/preview.mp4`, not an approved final video. No approvals
are created; the existing approval and final assembly workflow is unchanged.
The local preview includes the actual media audit, caption dwell/speed proxy,
audio level, decoded motion and near-repeat diagnostics. These are evidence
for editorial review, not human quality or semantic verification.

## Branch audit and selective consolidation

Base `main` 0449bb6; platform candidate 57c3512 passed both CI and documentary
preview. The candidate already contains versioned plans, clip lifecycle,
quality evaluator and adaptive strategy. Keep it as the single integration
line. The prior hybrid privacy branch 13d7343 passed both builds and includes
generic caption balancing, SRT proxy, decoded near-repeat and frame-motion
diagnostics. Reuse those implementations (and caption regression tests) here.
Do not blindly merge its smart-glasses/diary-specific demo, custom mechanism
assets or competing renderer/workflow changes. Its parent hybrid-direction
ab8f6cf shares the same work; duplicating its patches is unnecessary.
The validated character branch 6636ecc has authored pedestrian experiments
and already-reused neural dependency pin; do not import subject-specific
cutaways as default capabilities. The older subject-motion branch is behind
main, and commons-transcodes/license-discovery are divergent and need separate
compatibility review before incorporation. The web-handoff candidate overlaps
the generic duplicate-review code reused here. Preserve every branch; no
destructive cleanup or main/deployment change in this candidate.

## Acceptance

Three unrelated scripts (volcanoes, bread and solar panels) go through the
same pipeline with actual encoded video, narration, captions, quality checks
and stream-copy preview assembly. Regression verifies no implicit approval,
no hidden fallback for strict media, clip reuse on repeated input, and the
existing caption/duplicate audit. The local environment may substitute Flite
speech for unavailable eSpeak; CI uses real eSpeak. Neither this offline
graphic preview nor a passing test constitutes a professional video.
