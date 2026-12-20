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

## Structured footage retrieval experiment — 2026-12-20

Baseline: main 0449bb696a31e2c9716cff2048fc474434896ea9 (documentary
49828083603: 0 external clips, 9.5/40.869 seconds localized candidate motion)
and integration parent 55ca4a362c69c8b916e3d7fc5a6877e68f1ed6dd
(CI 50513922236: 247 passed, 5 skipped, 95 subtests; documentary
50513922264: 0 external clips, 7.5/40.869 seconds localized candidate motion).
Actual render logs include many rights/size rejections and sampled clip
semantic failures. These old legacy-documentary results are not evidence of
the new structured retrieval route.

The v1 renderer now passes explicit subject/action/setting to the existing
local-only verified Commons search. The previous search required every token
of the combined query (including action and arbitrary setting labels) in
provider metadata; this could reject relevant candidate clips before sampling.
Structured retrieval requires the full subject anchor in metadata, ranks
against the original full query and narration, and searches with up to three
non-filler action/setting tokens. If that search reserves no candidate, a
subject-only retry is allowed only within the existing 12 requests / 80 MiB
render-wide reservation, preserving one request per remaining batch shot
where possible. The original shot key, source identity, license restrictions,
byte/hash checks, sample crop, full-query and narration semantic thresholds
are unchanged. Legacy requests/cloud routing are unchanged. Aggregate
rejection stages are logged without exposing candidate URLs. This is
deterministic retrieval, not AI semantic discovery. Existing selected clip
versions remain immutable/reusable; explicitly rerender failed clips to try
the updated retrieval.

Local controlled HTTP replay, actual 360p H264/AAC exports with identical
script/narration/settings per comparison: wind turbine 0 -> 3.533 seconds,
river glacier 0 -> 3.433 seconds, commuter railway 0 -> 3.533 seconds of
synthetic source video routed into the final render (all three used standalone
graphics before). Decoded center-region before/after RGB mean absolute
differences: 126.5, 108.2, 112.4 / 255. All 9 exports decoded, all context
negative clips rejected, no source credits for rejected clips. Rights,
unrelated metadata and future-shot budget negatives passed. The source
videos are generated test patterns; model scores are stubs, local narration
is Flite, so these results demonstrate a routing defect fix, not actual
real-world relevance, rights clearance, neural delivery, purposeful motion,
or an editorial quality improvement. Local tests: 2 targeted methods (6
cross-topic subtests), 4 scene-contract and 5 adaptive-strategy methods
passed; all Python sources compiled. No new media retained/uploaded.
Full CI and actual live v1 acquisition remain pending. Do not promote main
until actual relevant footage is selected and independently reviewed across
unrelated topics, with real neural exports and existing acceptance gates.
Five additional exact-reference unittest methods passed (identity, rights,
checksums, replayed cross-topic export and limits). The broad Commons test
discovery also encountered an import error because the local environment
does not have pytest; pytest-only regressions and the full suite are deferred
to CI. Existing documentary workflow still exercises its legacy plan, so even
a green documentary build is not live evidence for this v1 retrieval change.
