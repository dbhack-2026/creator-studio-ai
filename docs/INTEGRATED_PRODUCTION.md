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

## Animation-first fallback — 2026-12-20

User direction: real-world footage is optional when a strong, relevant
original animation can explain the narration. Continue to prefer appropriate
moving footage when available, but prioritize actual animated visual
explanation rather than slides or a still-only fallback. Do not treat a lack
of footage by itself as the reason to abandon a useful animation. The
existing quality/rights/voice review stays in force; schematic motion is not
automatically meaningful original 3D or editorial approval.

Exact baseline: main 0449bb696a31e2c9716cff2048fc474434896ea9; integration
parent a38373dc8a707717040f7fd0971012deb2ae1d0f, CI 50571640256: 249 passed,
5 skipped, 101 subtests. Earlier real documentary 50570089663: technical
pass, 0 footage, 7.5/40.869s decoded candidate motion (18.35%), editorial
needs work. Baseline integrated adaptive graphics mostly revealed static
text. New optional `graphic.motion` on standalone sequence graphics accepts
only `stage_progression`, `rotation`, `separation`. These are data-driven
abstract diagrams, not generated code, topic-specific models, physical
simulations, or literal reconstructions. Rotation/separation need an
explicit creative-direction choice. The offline planner selects abstract
stage progression only when an ordering connective occurs between actual
label starts. Existing plans and stock/overlay behavior remain compatible.
When an adaptive scene explicitly requests motion, try moving media before
the schematic, not still photos; retain old behavior for plans without
motion. Existing frame cap (360 intermediate frames, <=12fps), cleanup,
30fps encoding, caption and audio pipeline are retained. Stage progress is
timed to estimated spoken label starts; not independently aligned speech.

Controlled 360p actual before/after exports with unchanged narration,
settings and Flite substitution for local missing eSpeak:
- Turbine rotation: 3.400s shot; independent localized motion proxy
  0 -> 2.5s; decoded body-region RGB changes at three separated intervals
  0.00/0.01/20.40 -> 12.49/9.87/7.97.
- Water freezing progression: 3.200s shot; 1.0 -> 1.5s; RGB
  0.00/6.58/1.73 -> 14.13/7.07/0.00. Final hold is intentional;
  the token arrives at the estimated spoken stage, not continuously moving
  for the sake of a motion metric.
- Railway separation: 2.467s shot; 0 -> 1.5s; RGB
  0.00/0.01/14.35 -> 13.76/13.44/9.71.
Total diagnostic localized motion: 1.0 -> 5.5s / 9.067s of shot time
(11.0% -> 60.7% on this slice, not a whole-video measure or verified
purposeful subject motion). All six final MP4s decoded. Contact sheet and
native vertical 1080x1920 30fps H264/AAC 3.500s rotation export decoded and
visually inspected; labels and captions visibly separated, schematic
still basic and not a photorealistic rotor or professional animation.
Three new unittest methods, four integrated production methods and five
adaptive strategy methods passed locally; Python compilation passed.
Local FastAPI/pytest/Kokoro unavailable; full CI pending. No upload,
deployment, publishing, paid resources or main promotion. The current
legacy documentary workflow is not evidence of this updated v1 route.
Next: use validated declarative native 3D primitives and authored
mechanisms to depict visible cause/effect, add camera/material/lighting
direction and varied compositions without per-topic code, validate
actual edited neural video across unrelated topics. Do not count schematic
screen time as verified 3D or lower editorial gates.

### Local native 3D schematic fallback (candidate)

The v1 scene contract now accepts `graphic.render_style: "studio_3d"`
only with a validated standalone schematic motion. Set
`CREATOR_SCHEMATIC_3D=1` and install Blender locally; the script planner
then selects this style for explicit narrated chronology automatically.
Rotation and separation remain explicit directions, never inferred from
ambiguous verbs. The same scene renderer is available through MCP and API.
Admitted moving footage still wins, and no cloud profile is changed.

The trusted Blender worker builds original beveled meshes, material,
three studio area lights and an orthographic camera. Rotation uses a
grouped assembly, separation two components on an axle, and progression
moves a token between stage markers at estimated narrated label onsets.
All shapes are abstract. The union of rendered silhouettes is fitted to
the caption-safe region at constant scale with no per-frame recropping.
No external assets, generated Python, uploaded models or network calls.
CPU limit: two Blender threads, 420x420 source, 16 samples, 8 distinct
frames/sec, 1–6s per shot, <=48 frames, 180s Blender + 60s encoding timeouts.
The output is 30fps (repeated native frames), not true 30fps 3D animation.
A missing/failed/disabled/out-of-budget renderer falls back to the existing
2D schematic, records requested/actual/reason, and removes temporary files.
Neither route claims a literal subject, verified action or editorial pass.

Exact baseline candidate 00b6e840: CI 252 passed/5 skipped; documentary
workflow passed, neither proves quality of this new v1 route.
Controlled local Blender 4.3.2, Flite test voice (Kokoro unavailable):
six landscape final MP4s decoded, with identical shot durations (3.400,
3.200, 2.467s). 2D -> 3D render wall time while three separate comparison
jobs ran concurrently: 1.7 -> 25.5s rotor; 1.6 -> 17.0s progression;
1.4 -> 14.9s separation. Body-region decoded RGB differences between
three separated samples: 13.36/13.63 -> 10.63/10.49; 12.60/5.44 ->
7.38/6.32; 17.85/20.27 -> 15.04/20.92. These demonstrate in-shot changes,
not greater editorial quality. Contact sheet reviewed and object framing
enlarged; one final vertical 1080x1920/30fps 3.400s H264 export decoded
and inspected. Visible render noise/upscaling in portrait; simple
schematics and low native frame rate are still draft quality.
Local contract, planner, disabled/failed worker and manifest tests passed;
optional native test is normally skipped in storage-free CI, separate
native comparison above executed. Existing schematic (3), adaptive
strategy (5), and production (4) unittest methods passed. No uploads,
paid resources, publishing, deployment, or main promotion. New CI pending.

Next: expand scene-directed geometry into meaningful topic-dependent
visual metaphors and explicit camera/shot variation; improve sampling and
motion cadence within a measured budget; verify full multi-clip edited
narrative before editorial promotion.

### Scene-directed native geometry and camera (candidate)

Extends the v1 `studio_3d` scene direction with compatible enumerations:
`studio_model: gear_pair` (rotation), `transport_channel`
(stage_progression), or `layer_stack` (separation); `studio_camera:
fixed|arc`. Requires the existing render style and motion, rejects
incompatible combinations, arbitrary geometry/scripts and cameras.
Omission retains prior generic schematic behavior. The offline planner
selects a channel only when explicit chronological labels and explicit
transfer-through wording occur; not all chronology is literal transport.
Gear and layer models remain explicit director choices. API/MCP parity.

The worker performs actual counter-rotating toothed meshes, movement of
cargo through an open channel, and depth separation of stacked components.
The optional slow camera arc changes real 3D perspective without applying
2D zoom and without substituting camera motion for subject motion. Geometry
is still illustrative, not an engineering-grade model or physical simulation.
For directed scenes the source increases from 420 to 480 pixels square
and adapts from 8 to 8–12 unique frames/sec with a strict 48-frame cap.
Same two CPU threads, 16 samples, 1–6 seconds, timeouts and 30fps encoded
output (repeated frames), cloud disabled and default renderer unchanged.
The manifest records actual model, camera, native frame cadence and
resolution; a 2D fallback records neither native geometry nor camera.
Clip review flags that fallback and requires semantic review of actual 3D.
Only studio clip fingerprints include renderer revision/availability;
previously disabled fallback versions are not reused when native becomes
available; unchanged nonstudio clips retain their identity. This is
availability-aware, not a guarantee of successful rendering or a retry
of every transient Blender error.

Baseline 334d3ba: CI 256 passed/6 skipped/104 subtests, documentary passed.
Local controlled generic vs directed actual MP4s (Blender 4.3.2, Flite
test narration instead of unavailable Kokoro, 360p landscape):
- Gear pair: 3.2s, 26 -> 39 frames, 8 -> 12fps, 30.5 -> 58.2s wall.
- Transport channel: 4.4s, 36 -> 44 frames, 8 -> 10fps, 28.6 -> 55.1s wall.
- Layer stack: 3.233s, 26 -> 39 frames, 8 -> 12fps, 23.4 -> 51.2s wall.
Timing is measured while three comparison processes ran concurrently.
All six MP4s decoded; contact sheet inspected across three separated
scene intervals. Body RGB deltas generic -> directed: gear 7.71/6.32 ->
10.07/12.15; channel 4.97/5.12 -> 12.23/15.48; layers 10.48/16.72 ->
9.46/13.50. Higher pixel change does not prove relevance, especially
with camera motion. The more pertinent geometry is visible in the
decoded frames, but the shots remain simple studio schematics with
limited resolution, palette, cadence and detail; approximately doubled
render cost, not editorial certification.

Local tests: studio 8 passed, 2 optional native skipped in the ordinary
unittest command; existing schematic 3, adaptive 5, clips 3, clip quality
3, production 4 passed (26 total). Python compilation passed. Native
comparison separately exercised all three new model families.

Actual integrated `produce_plan` on a two-scene conveyor explanation:
vertical 360x640, 6.521s, 103.8s wall including independent render,
clip quality assessment and assembly. Drive used gear_pair/arc; transfer
used transport_channel/fixed. Distinct composition IDs, no approval or
verified subject motion, caption audit measured, preview decoded and
frames from each clip inspected. Re-running exactly the same plan
produced zero new clips with identical selected versions. Optional
native regression now captures this assembly and reuse behavior.
No persistent test media, no upload, publishing, out-of-budget paid
services, deployment or main promotion. New remote CI pending.


### Preferred visual recovery (candidate)

The previous candidate fbad8c2c passed storage-free CI (260 passed,
7 skipped, 104 subtests) and documentary preview. The selected local
executor failed startup (environment offline), so this change is made
through the repository connector. No local tests or new native renders
could be completed this turn.

An actual decoded 2D fallback remains suitable for draft review after
the requested native 3D renderer fails. However, an unapproved fallback
with explicit studio_render_failed evidence is now eligible for bounded
preferred-visual recovery rather than being permanently reused. Technical
blocking issues remain blocking. Disabled/missing Blender and out-of-budget
directions are not retried (the existing availability-aware fingerprints
remain intact). A current approved version always wins; unapproved native
success is preferred over missed studio direction. For a usable transient
fallback, at most two current versions are attempted across repeated
invocations. If we reach the budget, a duplicate or nonretryable technical
failure, the prior playable version is retained and the outcome is explicit.
No automatic approval, no mutation of existing clips, no change to other
scenes or stock selection. A new direction/input fingerprint can be reviewed
independently. Retrying a usable fallback on the first pass may cost a
second render; max_attempts=1 still respects the invocation limit.

CI regression tests inject native worker failure at the renderer boundary
and exercise actual encoded 2D fallback, clip evaluation, persisted version
reuse, known-unavailable conditions and retry bounds. A separate policy
test models native recovery, preference and preservation of an approved
fallback. This does not certify a rendered native 3D output or editorial
quality. New CI is required; main unchanged, no publication or paid
services.

### Cohesive cinematic studio look (candidate)

Prior candidate 050fcda4: storage-free CI 263 passed, 7 skipped,
107 subtests, documentary preview passed. Local executor recovered.
V1 graphics accept optional `studio_look: classic|cinematic` only
with studio_3d motion. Classic remains the default for existing plans;
the local opt-in planner now picks the same cinematic preset for all
eligible chronological motion clips. API/MCP expose the enum. Other
media routes, admission limits, and stock preference remain unchanged.

The cinematic preset uses a consistent deep enamel/amber/satin nickel
palette, four warm/cool studio lights, 24 maximum Cycles CPU samples
(vs 16) with adaptive sampling; no denoising dependency. Geometry is
fitted to a larger fixed union of silhouettes (90% width/53% height
vs 82%/43%) and composited over a vignette and subtle fixed stylized
grounding shadow. The separate beat annotation is more compact and
caption-safe. These are authored looks, not real-world reconstruction
or a simulated physical environment. Source remains 480px square,
8–12 unique fps (30fps encoded via repetition), max 48 frames, two
threads, 180s worker and 60s encode timeouts; cloud disabled.
Fallback honestly reports requested look but no rendered actual look.
Changing the look changes only the affected clip fingerprint.
An assembly/engine studio look audit reports matching or mixed presets,
missing/mismatched native work and excluded other media. This is
metadata evidence, never proof of visual continuity or editorial quality.

Local Blender 4.3.2 / Flite test narration, controlled comparison
with same models, scripts, timing and native frame counts:
- Landscape layer stack: 3.233s, 39 frames; classic 66.3s wall ->
  cinematic 91.6s wall. Both decoded and frames at 18%, 55%, 85%
  inspected. 
- Vertical gear + channel narrative: actual two-clip production pipeline
  with each look independently, caption and clip review, unapproved draft.
Render times are concurrent CPU diagnostic measurements, not a guarantee.
Visible stronger contrast, larger focal object and quieter framing; still
simple abstract geometry, visible grain and limited motion cadence.
Local tests: 13 studio passed, 2 optional native skipped in default
unittest; 3 schematic, 5 adaptive, 3 clips, 6 clip quality, 4 production
passed (34 total); Python compilation passed. Actual native comparisons
were run separately and not inferred from unit tests.
  Classic 127.6s wall -> cinematic 170.9s wall, each 6.521s assembled
  360x640; drive 39 and channel 38 native frames both looks. All four
  individual clips were separately reviewed and both final previews
  decoded. Contact sheets inspected at three intervals per shot.
  Reassembling both unchanged plans after adding the audit produced zero
  new renders, matching_presets with 2/2 requested native shots and zero
  mismatches; no visual_continuity_verified claim. Compact labels remain
  somewhat redundant with captions, and full HD render quality was not
  evaluated in this comparison. Render time increased 34% vertical/
  38% landscape in this concurrent comparison. No persistent media,
  artifact upload, published video, paid services, deployment or main
  promotion. New CI pending. Next: richer geometry and more motion,
  reduce duplicate on-screen labels, try bounded noise reduction and
  verify release-quality neural narration on a multi-topic suite.

### Network relay motion and caption-only studio composition (candidate)

Prior candidate 16fa8b09 passed storage-free CI (268 passed, 7 skipped,
107 subtests) and documentary preview. New enumerated
`studio_model: network_relay` supports stage_progression with two or
three narration-grounded labels. The native worker builds an original
modular board with distinct linked stations, traversing amber packet,
and illuminated stage/link state. No additional invented hops; stage
onsets are estimated from narration word offsets, not measured protocol
timing or a factual simulation. The planner selects this model only
with explicit chronology plus a network-related subject, network cue,
and transfer verb. Other explicit motion choices remain compatible.
 
New optional `studio_annotation: beat|captions_only` preserves beat
annotation by default on existing plans. The opt-in local planner uses
captions_only for its eligible native schematic shots. This removes
duplicative beat text while retaining actual burned narration captions
and SRT. The object fits a larger fixed 92%-width/60%-height region,
leaving caption clearance. Model and annotation requested/actual
are recorded; a 2D fallback does not falsely claim the native network
or requested annotation. Scene fingerprints include the new fields.
API/MCP use bounded enumerations, no user scripts or arbitrary geometry.
Same local-only flag, 480px native source, 8–12 unique fps, <=48 frames,
two CPU threads, 180s worker timeout, no cloud/publishing change.

Local unit methods: studio 16 passed / 3 optional native skipped;
schematic 3, adaptive 5, clips 3, clip quality 6, production 4 passed
(37 total). Python compilation passed. Optional actual network
acceptance additionally checks amber marker screen displacement on
decoded frames, which is not proof of semantic or physical fidelity.

Native evidence using Blender 4.3.2, Flite test narration (Kokoro not
available here), actual encoded output:
- Same three-stage network narration, 360x640, 5.000s, 45 native
  frames in both baseline generic/beat and final network/captions_only.
  Generic wall 65.8s; revised network 110.7s. These runs overlapped
  other CPU jobs with differing loads, so not a strict benchmark.
- Automatic two-stage planner network, 640x360, 3.900s, 47 frames;
  revised native wall 110.3s. Worker initially had too-small markers,
  and revised larger packet/active top panels were re-rendered in both
  orientations. All five MP4s (baseline, initial two, revised two)
  decoded, final three contact sheets inspected.
- Three-stage final decoded amber centroid x at 12/42/72/93%:
  93.4 / 192.5 / 241.1 / 241.4 px (148px displacement over 360px
  width), showing movement and arrival. This is a localized image
  proxy, not independently verified subject motion. Bright pixels in
  former annotation band 65–74% frame height: baseline 757/757/927/923,
  revised 0/0/0/0, with spoken captions still visible beneath.
  The revised geometry better communicates relay than a generic rail,
  but still looks schematic, contains render grain, and is not full
  documentary/photoreal quality. Rendering remains expensive.
No retained private media, uploads, publishing, paid services or main
promotion. New remote CI pending. Next: broaden semantic animation
families beyond technical diagrams, improve camera/story transitions,
and control native grain/cost and full-video motion quality.

### Automatic three-beat process direction (candidate)

Parent b47ab71dfb3fbc306d017f115f3df7008bbc8b46: storage-free CI
50734060992 passed 271 tests, 8 skipped, 107 subtests; documentary
50734061030 technically passed at 40.869s, 9.5s measurable localized
motion (23.25%), 0/11 photographic coverage, still needs editorial work.

The script planner previously always produced two graphic labels, even
when an explicitly narrated First / Then or Next / Finally process had
three distinct clauses. It therefore bypassed the intermediate station
in the native network relay or abstract stage progression. Preserve
three bounded, contiguous spoken labels when that punctuation-delimited
pattern appears within an existing scene. Comparisons, ambiguous
chronology, incomplete stages and other patterns keep previous behavior.
No extra scenes, invented facts, changed narration, model generation,
cloud runtime changes or changes to approval rules. Longer scripts
still use the existing scene chunking and native time/frame limits.

Controlled actual encoded landscape 360p comparisons (synthetic five
second tone, same narration, timing and settings): network relay,
bread making and volcanic eruption each 2 -> 3 stage labels; six
exports fully decoded. Mean decoded pixel change in the center station
region (outside captions): 7.16, 7.05, 7.05 respectively; same duration
and no credits. This demonstrates an extra visible stage, not increased
overall motion, actual subject realism or professional editorial
quality. Changes invalidate the affected per-clip input fingerprint
while retaining the independent fingerprint of the unchanged clip.
Three targeted local tests passed (including three encoded pairs);
four surrounding contract/planning regressions passed, compileall
passed. Local pytest unavailable; full remote CI pending.

Actual automatic local native network export: Blender 4.3.2,
360x640 portrait, 3.000s synthetic tone, 36 unique frames at 12fps,
480px native source, 30fps output, actual network_relay and captions_only
reported. Complete FFmpeg decode passed. Four sampled exported frames
at 10/40/70/93% visually inspected: the amber packet moves from the
first station through the middle to the final station, with captions
showing each corresponding spoken clause. Amber centroid x (upper 68%
only): 97.4 / 205.5 / 245.8 / 241.1 px. This is an image-coordinate
proxy, not independent verification of factual/physical subject motion.
No natural speech, real-world footage, full-HD, or full documentary
quality improvement demonstrated by this diagnostic. No media upload,
paid resources, publish, deployment or main promotion.

### Seed germination — an organic growth family (candidate)

Parent 7c4b7424742be305064f0f528dcd5df5f95e3447: storage-free CI
50878468220 passed 274 tests, 9 skipped, 119 subtests. Documentary
50878468179 passed technical checks but remains at 9.5s localized
motion / 23.25% and 0/11 photographic coverage; not editorially ready.

Add an enumerated `seed_germination` native studio model, requiring
exactly three narration-grounded stages and stage_progression motion.
The automatic offline planner recognizes a narrow explicit First seed
hydration/swelling, Then/Next root growth, Finally shoot growth pattern.
Ambiguous, negative, reversed, unrelated or two-stage scripts keep their
previous behavior. No arbitrary geometry input or generated code.

The original cutaway uses a stationary soil section with a swelling
seed, tapered root and lateral branch, then a growing green shoot and
unfolding leaves. Growth is drawn along bounded Bezier curves rather
than translating a generic token. Each phase uses estimated narration
onsets, not a botanical simulation, species claim or real growth rate.
A fixed camera retains continuity while the caption-only composition
retains actual narration captions. If Blender is missing/disabled,
the existing abstract 2D fallback is retained and cannot report native
germination as actual. Existing 48-frame, CPU, timeout, render-size and
local-only constraints remain. No model or request from this change
is required for existing scenes; other clip fingerprints are unchanged.
Three focused tests pass (direction, validation/cache, actual encoded
2D fallback); five surrounding contract/planning regressions and
compileall pass. Optional native acceptance checks an actual decoded
portrait export for visible late-stage green shoot pixels outside the
caption region; this is an image proxy, not botanical verification.

Two actual local Blender 4.3.2 portrait 360x640 exports (3s synthetic
tone, 36 native 480px samples at 12fps; 30fps encoded) fully decoded.
Visual inspection of the first version found a small apparent gap
between stem and leaves. Revised choreography completes the stem
before unfurling leaves from its tip. The second render contact sheet
at 12/49/70/96% visibly shows seed swelling, root initiation, branched
root, and connected green seedling. Green pixel count in the upper
60%: 0/0/0/148 (same threshold as the optional native acceptance).
The fallback was separately encoded and decoded. This confirms a
distinct organic scene and its motion, not photorealism, natural
speech, measured biological timing, or full documentary improvement.
No media uploads, deployment, publishing or paid resource changes.
Main unchanged; new remote CI pending.

### Narration-directed cinematic composition (candidate)

Parent 308a9d1b821d6166ff067868c8edc37bdc40e426: documentary preview
50899486930 passed. Storage-free CI 50899486654 was cancelled during the
pytest step, not a reported assertion failure; last completed suite
7c4b742/50878468220 passed 274 tests. New full suite is required.

The pure `cinematic_direction.reveal_pose` helper provides bounded,
smooth camera yaw, orthographic framing and key/fill/rim multipliers
with two or three narration-derived beat anchors plus a final settle.
No user-supplied camera transforms, executable scene code or external
dependencies. The existing Blender renderer applies these tracks to a
model's authored baseline camera and lights while the model's object
motion proceeds independently. The automatic local planner selects
`studio_camera: story_reveal` for network relay and transport channel;
seed cutaways keep their fixed camera. Existing explicit fixed/arc
presets remain valid. Only stage-progression scenes may request this
preset. The first view is wider, the camera gradually follows the
transfer and settles in a closer view. This is illustrative direction
based on estimated word onsets, not verified subject motion.

Safety: bounded 48-frame budget, unchanged CPU/timeout limits and
native resolution. Reject native alpha silhouettes touching the frame
edge before compositing or encoding; fall back honestly to the existing
2D renderer. A successful native output records the actual camera
and `schematic_direction_actual: narration_beats_v1`; fallback cannot
claim either. The modified camera changes only the affected clip
fingerprint. No retroactive reinterpretation of approved fixed/arc clips.

Local tests: eight passed (including prior seed + scene-plan checks),
two native-only methods skipped in the default run; four additional
checks passed, including native edge-clipping rejection. Compilation
passed. Actual rendered native diagnostics below.

Two actual local Blender 4.3.2 outputs (portrait 360x640 network relay
and landscape 640x360 transport channel) completed and fully decoded.
Both 3s synthetic-tone clips used 36 native 480px frames at 12fps and
30fps final encoding. Four frames at 10/40/70/96% of each clip visually
inspected: moving objects and changing perspective coexist, with all
geometry within the native crop and caption areas kept clear. As a
decoded framing proxy, bright-subject bounding box width/height over
the upper 62% changed from 277x114 to 320x176 (network) and 323x118 to
338x194 (transport) measured with max(RGB)>100 and sum(RGB)>220. These
changes reflect combined camera angle, zoom and lighting, not a
standalone subject-motion score. Neither clip proves photorealism,
full-HD output quality, natural speech, or professional documentary
quality. No claim of full-film improvement versus prior baseline.
No publishing, media uploads, deployment or paid resources.
Main unchanged; new CI pending.


### Multi-object choreography (candidate)

Parent ca52cbd6b9ab75beb1be898209488a32c74c109a: storage-free CI
50970167648 and documentary preview 50970167671 both passed.
A new trusted object_choreography helper interpolates bounded xyz
tracks independently, with continuous smoothstep transitions and
strictly increasing time anchors. The component_assembly native
model uses a stationary base and separated moving modules: two
independently timed actors align and seat before an open cover
descends onto its support posts. The reveal camera and lighting
track remains independent of the object tracks. This is a conceptual
assembly recipe, not an engineering simulation. Only a narrow
explicit positive First base / Then parts align / Finally cover
closes narration pattern selects it automatically. Existing scenes
remain compatible; the native 2D fallback cannot claim the actual
assembly choreography. Original trusted procedural geometry only,
no new dependencies or cloud services.

Added tests for ordered actor tracks, invalid coordinates and timing,
clip identity, planner rejection, encoded fallback and optional native
render/decode with decoded subject-region change. The local rendering
environment failed to start (environment_offline), so neither local
Python tests nor Blender output could be executed in this iteration.
The standard existing documentary preview job now runs the focused
native assembly acceptance after installing Blender, using its existing
standard runner and temporary media cleanup via TemporaryDirectory;
no additional job or artifact uploads. Await actual CI results before
claiming success. No publishing, deployment, paid resource changes or
main promotion.

### Lazy recovery from rejected moving-media searches (2026-12-22)

Exact parent e59d2ad7c68e9df05385cb86ac6b09fd8ce5acd7; main
0449bb696a31e2c9716cff2048fc474434896ea9. Parent storage-free CI
50997933260 passed 284 tests, 12 skipped, 127 subtests; parent documentary
50997933263 completed 40.869s, one licensed photograph, six original
3D shots, zero external video, 7.5s/18.35% decoded motion candidate
coverage and editorial rejection. Main documentary 49828083603 had
zero photographic shots, seven original 3D, 9.5s/23.25% decoded
motion candidate coverage. Neither is purposeful-motion verification.
Actual parent logs showed zero eligible results for many queries and
all reserved video candidates rejected during clip semantics.

The active local verified Commons search now attempts a lazy alternate
after the primary provider exhausts its candidates, rather than losing
the retry once any metadata-eligible item is returned. Structured
shots retain the full subject anchor and can retry without action
modifiers; legacy shots with rejected candidates use the existing
bounded narration-enriched variant. Legacy empty searches do not
consume the scarce retry. One retry per primary, spare search capacity
only after reserving later shots, unchanged 12 searches/render, 16
results/search, two reservations/search, 80 MiB cumulative verified
search bytes. No cloud change, URL-policy expansion, threshold change,
or semantic bypass. A selected retry retains source hash and credits.
This is retrieval recovery, not an LLM or independent editorial review.

Local controlled before/after tests with replayed official metadata
and actual encoded 640px synthetic source files (360p output,
identical three-second tone and script): battery technology, volcanic
eruption and mountain railway each 0 -> 2.5s independently decoded
candidate motion, one -> two searches; accepted-first controls use
only one search, narration-negative controls fall back without credits,
and accepted bytes match verified source SHA-256. Full decode succeeded
for all 12 exports. Synthetic pixel discriminator, not real CLIP,
actual source rights or Kokoro; no full-film quality improvement claim.
Existing handoff, visual-plan and retry tests: 18 passed; compileall
passed. Full candidate CI and real documentary verification pending;
no publication, deployment, artifact upload, paid resources or
main promotion. Next: inspect whether a genuine moving source
survives retry and semantic verification; if not, improve source
availability and shot intent, not thresholds.

### Per-beat stock intent extraction (2026-12-22)

Parent 4b989a2998b3dcd2c8069e73bc139c5d01cd79cd, main
0449bb696a31e2c9716cff2048fc474434896ea9. Parent storage-free CI
51055472526: 286 passed, 12 skipped, 130 subtests. Documentary
51055472594: 40.869s, 0/11 photographic shots, seven original 3D,
9.5s/23.25% decoded motion proxy, editorial rejection. No accepted
external video; retry search yielded zero eligible candidates,
and available clips were still rejected on semantics. The old
script planner also used the full project title as the subject
for every beat, even when that title was absent from the spoken
scene. This is a separate, controllable retrieval defect.

New bounded offline extraction in the existing stock-enabled
script planner recognizes a simple positive explicit actor +
observable-motion verb + optional spoken location. No inferred
subjects, topic library, generated code, or new dependencies;
negation, ambiguity, conditional/modal and complex clauses retain
the previous fallback. Comparisons, process scenes, non-stock plans,
existing authored scene-plan contracts, narration, labels, and
IDs are unchanged. This is a narrow grammar, not general NLP or
factual verification. Provider rights, bytes, search budgets and
three-frame subject/narration gates are unchanged.

Controlled identical scripts, 360p output and three-second test
tone, actual source encoding and replayed metadata: wind turbine
blades (title Clean energy), basalt lava (Geology field notes),
mountain railway trains (Alpine journeys). Before: title anchor
rejected matching subject metadata and produced fallback graphics.
After: per-beat anchor acquired and hash-verified a moving clip;
each decoded motion proxy 0 -> 2.5s, center-frame RGB mean
difference 95.09 / 83.45 / 97.67 respectively; all nine exports
fully decoded, duration preserved, and narration-negative controls
fell back without credits. The test-only scorer measures a bright
moving fixture rather than semantics; no genuine CLIP, Kokoro,
real-world relevance, or full-film quality claim. Two-beat planning
and uncertainty rejection covered, targeted regression methods
passed, compilation passed. Standard CI pending. Existing legacy
documentary fixture does not exercise the new script planner;
its success would not prove this milestone's general editorial
quality. No upload, paid resources, publication, deployment or
main promotion. Next: genuine stock-enabled structured preview
validation; if eligible media remains scarce, address acquisition
rather than change the acceptance thresholds.

### Bounded recovery of adaptive stock fallbacks

Validated previous candidate 3525401cc575579f4a40258b6ce1bb4f6c8a0f36:
CI 51094795792 reported 288 passed, 12 skipped, 146 subtests.
Documentary 51094795611 decoded 40.869s with 1/11 photographic
shots, six original 3D shots, no external moving footage,
7.5s/18.35% candidate motion and editorial rejection. Searches
returned zero eligible candidates. Technical success alone is
not release evidence.

The integrated clip controller previously treated a technically
valid adaptive still or authored graphic as permanently reusable,
even when moving media discovery had actually failed. Now only
stock-enabled adaptive action/process scenes with a recorded
missed moving-media search allow a bounded preferred-visual retry.
No retry for comparisons, disabled stock, unavailable semantic
model, missing annotations or technical blocking issues under
this rule. Each active scene plan has at most two versions in
this recovery path; approved versions take priority, fallback
versions remain stored, and a recovered candidate still requires
operator review. No schema or fingerprint migration: existing
unapproved fallbacks can be assessed under the new policy.
No new provider, semantic threshold change or dependency.

Controlled production entrypoint (script -> immutable clip
versions -> assembled preview), same three unrelated scripts
and fixture transport as the prior milestone: wind turbines,
basalt lava, mountain railway trains. First search and its
subject retry deliver no eligible bytes; the next render can
retrieve a hash-verified synthetic moving source. Baseline one
graphic render vs two renders with recovery; decoded candidate
motion 0 -> 2.5s on each topic, metadata queries 2 -> 3 each.
Persistent absence stops after two versions and four searches.
Reuse of successful recovery makes no extra render/search.
All previews are decoded; no auto-approval or publication.
The synthetic source, test-only decoded-pixel scorer and
three-second tone are controlled pipeline evidence, not real
world visual relevance, Kokoro or professional video quality.
Live media availability remains a release blocker. CI and actual
documentary results for this change must be inspected separately.

### Narration-directed rotation geometry (2026-12-22)

Parent 221ffa435025d49727494d510b89c087b66d3f32; main
0449bb696a31e2c9716cff2048fc474434896ea9. Actual CI 51103594949:
290 passed, 12 skipped, 149 subtests. Documentary 51103594905:
40.869s, zero external footage, 0/11 photographic shots, seven
original 3D, 9.5s/23.25% decoded motion proxy, presentation
needs editorial work. There is no sustained full-film improvement.

Explicit positive single-action rotational narration previously
routed through kinetic text even when a matching 3D recipe could
be authored. The existing script planner now recognizes narrowly
bounded wheel, wind turbine blade and two-gear rotation clauses,
uses the trusted rotation contract and selects distinct native
geometry (two new original meshes/assemblies, plus existing
gear pair). A fixed axle and support remain stationary while the
actor rotates; native captions-only mode avoids duplicate text.
No simulated speed, precise engineering structure, environment,
or actual photographic claim. Without Blender the planner uses
the existing abstract rotating 2D primitive; unsupported,
figurative, negative or complex clauses keep prior text routing.
Stock-first retrieval/verification is unchanged, with abstract
motion preferred over stills when moving media is unavailable.
No new dependency or arbitrary generated code. HTTP model and
camera enum now match the native allowlist (including previously
missing assembly and germination options); MCP tool docs aligned.

Actual CPU Blender 4.3.2 plus FFmpeg local script-to-clip-to-preview
acceptance: matched baseline, 2D, and native outputs, landscape
360p, identical 1.25-second synthetic tone, all nine files fully
decoded. Three successive native center-frame RGB differences:
turbine 28.90/28.32/36.87; spoked wheel 14.59/14.20/23.63;
gear pair 10.30/9.74/15.97 (fixed camera, cropped subject region,
no beat annotation). Native frames differ between all adjacent
model pairs; duration maintained. Baselines and 2D also move:
this is evidence of authored object motion and visual distinction,
not a numerical superiority claim or professional quality score.
Stock recovery and planner intent regression: four tests passed.
Native + planner acceptance: two tests passed; compilation passed.
Local pytest/FastAPI are unavailable, so API schema parity test
and full suite are delegated to existing CI. Documentary runner
now executes the native rotation acceptance on its existing
Blender installation, no extra runner or artifact publication.
Native clip test is opt-in otherwise; standard CI tests 2D.
No paid resources, deployment, publication or main promotion.

### Reversible hinge actions (2026-12-23)

Parent b02432decbfaa3a05b48d59855ad4cf6a6a3a9b6; main
0449bb696a31e2c9716cff2048fc474434896ea9. Documentary 51112380265
passed native rotation acceptance (89.242s, distinct decoded
models) and technical export; final 40.869s, zero external footage,
0/11 photographic shots, seven original 3D, 9.5s/23.25%
decoded motion proxy, editorial review still required. CI
51112380180 cancelled before tests during slow apt downloads
on the ubuntu-latest runner, not a verified code/test failure.

The script planner now recognizes explicit positive hinged door
and lid opening/closing clauses. It selects two bounded directional
motion primitives (hinge_open, hinge_close), with native door
and lid variants and a shared fixed-pivot eased path reversed
for closing. Door uses a vertical edge axis, lid a horizontal
edge axis, with distinct stationary structures, fixed camera,
and caption-only native composition. The CPU-native worker uses
only trusted procedural meshes and no external assets. Generic
2D fallback depicts a pivot, sweep, and moving endpoint, without
pretending to reproduce a specific object. Unsupported or
uncertain language remains on the previous route. Stock gates,
clip versioning, and review requirements remain unchanged.
HTTP enum and MCP docs expose the new directions/models; schema
parity tests cover motion, model and camera options. There is
no engineering dimension, speed, actual world fidelity or
professional quality claim.

CI recovery: Storage-free CI pins the standard ubuntu-24.04
image and installs only missing multimedia packages. Its
15-minute guard and no-cache/no-storage configuration remain.
YAML and dependency-install Bash parse locally; effectiveness
must be confirmed by new CI. Native hinge acceptance runs on the
existing documentary runner using its Blender install and
temporary directories, no extra job or artifact upload.

Actual local Blender 4.3.2/FFmpeg end-to-end tests across four
action variants: door open, door close, lid open, lid close.
Matched baseline text, 2D and native previews, 360p landscape,
1.2s synthetic tone, all 12 exports fully decoded. Native
subject-region start/end mean RGB differences 20.78 / 21.72 /
18.33 / 19.13. Opening-vs-closing same-time endpoint-pair
distance vs reversed endpoint-pair distance: native door
42.73 -> 7.55, lid 37.59 -> 9.61; abstract 2D door
18.64 -> 3.64, lid 18.63 -> 3.63. This verifies direction
rather than equating arbitrary movement with successful action.
Inspected native door and lid start/end stills; stationary
structures and moving panels visible. No claim that the clips
are photoreal, Kokoro-quality, or editorially approved. Native
test plus planning passed (169.037s); separate 2D plus planning
passed, three direction/intent regression methods passed,
compileall passed. Full pytest/API unavailable in local runtime
and must be checked in CI. No publication, deployment, paid
resources, media upload or main promotion.

### Independent multi-actor pose tracks (2026-12-23)

Parent 682c8f472200ce6488f13a686f7b71b2cadfc939; main
0449bb696a31e2c9716cff2048fc474434896ea9. Documentary 51140894400
passed assembly, rotation and hinge native acceptance, including
reversed endpoint-pair differences for door 42.48 -> 7.50 and
lid 37.50 -> 9.60. Final legacy documentary remains 40.869s,
0/11 photographic shots, seven original 3D, zero external video,
9.5s/23.25% decoded motion candidate coverage, needs editorial
work. CI 51140894581 progressed past package and Python setup
to actual pytest, then cancelled 33 seconds into tests at its
15-minute job limit. No test failure was shown. Budget now
bounded at 20 minutes on the same standard runner, not a
larger runner, cache, artifact or paid-service change. Must
verify new CI before claiming recovery.

The existing trusted object choreography helper now combines
independent bounded xyz translation and xyz Euler-radian tracks.
Endpoints are held exactly. Two three-beat native recipes use
the same helper, with fixed scene geometry and camera:
(1) hinged lid opens, tray rises, tray lowers; lid holds open.
(2) hinged gate opens, cart passes, gate closes; cart waits
outside the gate's sweep and clears before the gate closes.
Neither is a collision solver, dimensioned engineering model
or assertion of speed. The explicit script planner recognizes
only complete positive ordered clauses, not inferred relationships.
Three-stage contract, HTTP enum and MCP docs enforce the
existing allowlisted models. Generic abstract stage progression
remains the 2D fallback and makes no claim of native choreography.
No change to stock verification, clip approval or media delivery.
The existing documentary job will test the two new native
candidates, with optional native baselines disabled in CI to
bound added time; standard CI includes the 2D, track and plan
tests. No extra runner/job or publishing.

Local actual CPU Blender 4.3.2/FFmpeg production acceptance:
six complete 360p previews (2D, old generic native progression,
new native model per script), identical 2.1s synthetic test
tone, all fully decoded. Fixed-camera subject-region successive
RGB differences generic -> new: lid/tray 9.53/9.02/7.40 ->
22.52/10.92/11.05; gate/cart 9.53/9.02/7.40 ->
6.70/6.18/9.78. Differences establish changes in all phases,
not a motion-score improvement or professional quality claim.
Inspected actual lid start/raised/lowered and gate wait/clear
frames. Native acceptance method passed. The concurrently
started test process retained the pre-fix endpoint arithmetic
and failed the exact-rest equality check; endpoint holding
was corrected and the updated track/planning suite (including
2D export) passed separately, as did existing assembly tests
and hinge/rotation direction regressions. Full local pytest/API
not available; next CI must verify parity. No main promotion,
paid services, deployment, artifact uploads or publication.

### Continuous original soundtrack at assembly (2026-12-23)

Parent 0ce8939a5826e9f6be0ae52658104a35d55c0951; main
0449bb696a31e2c9716cff2048fc474434896ea9. Actual storage-free
CI 51254742368 completed: one failure, 297 passed, 12 skipped,
169 subtests. The failing studio-contract test incorrectly
treated any other model name as an incompatible motion when
multiple allowlisted rotation models are valid. It now checks
genuinely mismatched motions and explicitly verifies compatible
rotation alternatives. Targeted test passes locally. Native
documentary 51254742418 passed both multi-actor tests (RGB
phase differences 22.4/10.79/10.94 lid, 6.69/6.13/9.86 gate);
legacy film remains 40.869s, 0/11 photographic shots, seven
original 3D, no external moving footage, 9.5s/23.25% motion
candidate coverage, editorial review still required.

The local production and explicit approved assembly CLI now accept
--original-score (off by default). It reuses the existing original
procedural music generator and sidechain ducking, mixing a single
continuous bed after all selected clip versions are concatenated.
No clip regeneration, assets, external service or video re-encoding.
Temporary source length is bounded to 60 seconds, looped for longer
films, with attribution and source SHA-256 recorded. The encoded
video payload hash must be unchanged; duration delta <=0.10s
and independently measured AAC mastering must pass before replacing
the draft. Unsuccessful mixing discards the new export, preserving
previous output and clip versions. Existing approval requirements
still apply; no editorial verification is implied.

Real before/after rendering exposed non-monotonic AAC DTS across
clip joins. The finishing path resamples against source timestamps
and emits a continuous audio-sample clock before the existing
ducking filter. The old single-film music path remains unchanged.
Controlled 360p tests across geology, bread and solar power:
three clips/topic, 3.2s 900-Hz test tone per clip, unscored and
scored exports. End-to-end decoded low-band RMS in windows on
both sides of the two cuts: 20.69 -> 62.85, 47.44 -> 87.00,
20.69 -> 54.02, and 47.44 -> 52.80 respectively per topic.
These are evidence that the bed spans both cuts, not an audio
quality score. All six previews fully decoded, no rerender,
unchanged video payload/captions, original credit, independent
loudness acceptance; explicit approved assembly remains gated.

Independent six-clip spoken preview using actual FFmpeg Flite
synthesis (not Kokoro): 26.121s unscored -> 26.200s scored,
-16.21 -> -16.08 integrated LUFS, true peak -3.17 -> -3.02
dBTP, no rerender, same encoded video payload/captions and
measured caption audit. This is actual assembly integration,
not verified natural narration or professional quality.
Local full pytest/API unavailable; standard CI must rerun.
No deployment, publication, paid services, artifact delivery
or main promotion.
The final finishing guard also measures video stream start time,
duration and frame count; it rejects timing drift greater than
one 30fps frame or any frame-count change. Direct repeated
remux of the 288-frame test export preserved 9.800s video
duration and moved video start by less than one millisecond.
Failed-score cleanup and explicit approval gate tested. Full
multi-topic suite and corrected studio contract passed locally;
the final timing guard was additionally exercised independently.

### Action-first verified footage reservations (2026-12-23)

Exact parent 61a81ff094784ddcfbdee1d9d8b4881af8d4db03; observed main
0449bb696a31e2c9716cff2048fc474434896ea9. Parent CI 51296792217:
300 passed, 12 skipped, 172 subtests; documentary 51296792186:
40.869s H.264/AAC, 0/11 photographic shots, seven original 3D,
0 accepted external footage shots, 9.5s/23.25% decoded candidate
motion, -17.1 LUFS, -2.45 dBTP. Editorial review needs work.

Verified Commons discovery reserved only two candidates on lexical
context ranking; structured action inflections could be outranked by
static setting-only metadata. Prioritize bounded English action-token
inflection overlap (including title evidence) before reservations,
preserving old contextual order for ties. The provider registry now
retains verified search ordering instead of applying a second generic
rank. No extra queries, downloads, maximum bytes, rights, subject
eligibility or semantic thresholds; unchanged legacy ranking with no
structured action. The action ranking is a heuristic, not proof of
motion, relevance, negation understanding or semantic quality.

Controlled cross-topic actual decoded 360p exports with identical
plans and synthetic test audio, API replay and pixel-score stub:
industrial rotor, glacier ice, commuter train: 0.0 -> 2.5 seconds
decoded candidate motion each; downloads 2 -> 1 each. No increase
in searches or output duration; context-negative moving samples were
rejected without credit. SHA-256 binding and full decode checked.
Five local unittest methods passed (three topic subtests plus bounded
retry and rights regressions); compileall passed. Full CI and live
footage relevance remain pending. Not a professional visual milestone,
no real-footage or Kokoro claim. Main promotion withheld.

### Source diversity across independently rendered clips (2026-12-23)

Parent d8aac01d1685a71a12cd64badd01644d8b237152; observed main
0449bb696a31e2c9716cff2048fc474434896ea9. The parent's Storage-free
CI (51342977545) and Documentary preview (51342977536) completed
successfully. No main promotion.

The local stock-enabled script-to-preview path now tracks source
identities already chosen in the current timeline. If an unapproved
clip repeats one, it first checks existing current versions, then
allows at most one additional persisted diversity render per scene/input
within the existing version limit. The render excludes earlier source
identities from the existing candidate selection. It must retain the
same media kind, pass the existing evaluation, and cannot downgrade
previously accepted semantic evidence. Unavailable alternatives retain
the original eligible clip; approved clips always remain selected.
The exclusion attempt is recorded in the new version metadata; clip
fingerprints remain independent of other scene contents/order. Explicit
assembly continues to honor the operator's chosen versions exactly.
A different source ID is not proof of different decoded content; the
existing exported-frame near-repeat diagnostic remains authoritative
as a proxy, not editorial certification.

Controlled before/after local 360p assembly on two unrelated topics
(train and glacier), using synthetic fixture video sources and fixed
test-tone audio, with all remote providers disabled: decoded near-repeat
candidate pairs 1 -> 0 in each case. One extra clip render, no change to
the first clip or sidecar captions, full video decode. Repeated production
reuses the replacement with zero renders; approved repeated source is
preserved; exhausted alternatives preserve the original with no further
diversity renders. A separate regression checks that a previously
semantically accepted source cannot be replaced by an unverified
candidate merely for diversity. The fixture clips do not establish
semantic relevance, natural narration or professional visual quality.
No deployment, paid service, artifact upload, publication or main promotion.

### Scene-local camera direction for contextual stills (2026-12-23)

Parent 7d241af890f910a165c573189dc03920d9362a53; observed main
0449bb696a31e2c9716cff2048fc474434896ea9. Previous storage-free CI
51374552407 and documentary preview 51374552461 completed successfully.

The adaptive photographic fallback now selects centered, smoothstep
camera direction from the actual scene's explicit framing wording:
close-up/detail pushes in, wide/context pulls back, ambiguous or
negated framing, very short narration, and annotated photographs stay
fixed. Unspecified unannotated stills pull back to reveal context.
The motion is capped at 1.06x. The already-admitted base crop and an
additional conservative 1.07x centered crop must pass the existing
subject and narration model checks; a failed or unavailable tight
crop keeps the base framing. This is a bounded endpoint heuristic,
not a guarantee of every intermediate frame's relevance. Camera
metadata records planned/requested direction and crop evidence; stills
remain contextual, never credited as verified subject motion. Native
animations, moving stock, legacy scene-filter behavior, caption timing,
rights and approved clip records are unchanged. Existing cached clips
are retained; the change applies to newly rendered clip versions.

Two complete actual 360p landscape previews across unrelated topics
(glacier and engine), four independently rendered clips each, synthetic
photo marker and fixed test-tone narration, stubbed semantic scores.
Decoded red-marker widths at 0.15s and 1.95s were 400 -> 422 pixels for
push, 422 -> 400 for pull, 400 -> 400 for rejected tight crop and
400 -> 400 for annotated still, in both topics. Both assembled
previews passed full decode and measured caption audit; no automatic
approval. These validate actual camera execution and crop-gate
fallback, not relevance of synthetic images or editorial quality.
No paid APIs, deployment, artifacts, publication or main promotion.

### Speech-chunk-driven visual beat timing (2026-12-23)

Parent b7ddbdea02b1eaa6009f9a4c50ba048a112ef3ef; main
0449bb696a31e2c9716cff2048fc474434896ea9. Parent storage-free CI
51398741345 and documentary preview 51398741689 completed successfully.

The visual engine previously estimated every label/animation beat from
the proportion of spoken words in the whole scene, even if the neural
speech engine supplied measured chunk durations. The common label
schedule now maps labels to complete ordered speech chunks, then
estimates only within each chunk. Strict text and token coverage,
positive finite durations, duration agreement within 0.10s, and
minimum phase separation prevent malformed or unrenderably short
chunk data from driving visuals. Single-chunk or unavailable timing
keeps the existing estimates. Kinetic/sequence/comparison graphics,
native and 2D schematic stages, legacy plate reveals and hybrid
annotation overlays consume the same scheduling rule. Animated
opening labels retain the established time-zero convention. Source
metadata records the actual schedule method and beat seconds, not
verified word alignment. This does not change the speech itself,
scene duration, stock admission, clip fingerprints or approval.
Existing cached clips retain their prior rendering; new generation
uses this scheduling when measured chunks are supplied.

Actual two-topic before/after production comparisons (energy and
garden), two independently rendered 360p landscape clips per topic
(animated sequence and 2D schematic), exact same fixed 4s synthetic
audio source in both runs. With measured durations of 3s then 1s,
second visual onset changed from estimated 2s to 3s. Exported
center-region RGB MAD at 2.65s (after old beat, before new beat) /
3.75s (both settled): energy sequence 13.73/0.76, schematic 6.73/1.03;
garden sequence 13.35/0.29, schematic 6.64/1.09. All four assembled
previews fully decoded and caption audit passed; total duration within
0.05s before/after. Tests cover malformed chunk fallback and static
reveal/overlay scheduling.

Independent actual offline Flite speech experiment: two separately
synthesized clauses measured from PCM sample counts; actual assembled
4.321s clip with visual second beat at 3.25s, measured caption audit
and complete decode. Flite is a local experimental fixture, not an
integrated production TTS change, not Kokoro verification. Existing
Kokoro multi-chunk output is consumed when available; eSpeak remains
estimated because its current interface returns no chunks. No
professional editorial certification or verified live-footage claim.
No paid APIs, deployment, artifacts, publication or main promotion.
Local new test suite: three methods passed, including two multi-clip
before/after subtests. Seven existing camera, stock-overlay and
schematic unittest methods passed with the test-tone speech fixture.
Planner/API pytest module could not import locally (pytest not
installed); full standard CI is required. Source compilation passed.

### Measured within-clip wide/detail edit (2026-12-24)

Parent c588889d5e6863b33a515b86d71c35d701e82ba6; main
0449bb696a31e2c9716cff2048fc474434896ea9. Parent storage-free CI
51406941726 and documentary preview 51406941820 both completed
successfully.

A narrow local adaptive moving-footage path can now cut from its
already verified centered context composition to a 1.25x detail
composition at a measured narration chunk boundary. It requires two
complete matching speech chunks with explicit positive wide/context
then close-up/detail wording, 6–24 seconds total, at least two seconds
per side, sufficient source resolution for the crop, full non-looped
source interval, and successful subject and second-clause verification
on three decoded conservative tight-crop samples. At most three
proposals per renderer invocation, no new source requests/credits.
No change to moving stock without explicit direction, annotated or
native shots, cloud paths, captions, audio assembly, or clip approval.
No automatic replacement of existing clip versions. Unsupported,
semantically rejected, or failed cut encoding retains the original
admitted footage. The final detail encode also verifies exact expected
frame count and duration tolerance of one frame. The existing decoded
motion audit and clip evaluation exclude pairs near this authored cut
so changing the composition cannot itself earn motion credit.

Controlled actual 360p synthetic moving-video fixture comparisons on
rotor and glacier topics, with test-tone audio, identical measured
chunks and stubbed semantic acceptance: red marker decoded at 2.5s
and 4.5s was 200 -> 200px in baseline, 200 -> 249px with the
3.5s cut, 200 -> 200px when crop verification rejected; forced
optional encode failure also retained baseline 200 -> 200.
Assembled exports fully decoded, decoded PCM SHA-256 and SRT bytes
identical for all comparisons, durations matched within 0.05s.
One source and credit per shot; no automatic editorial approval.
This is two compositions of the same source, not independent footage,
a real-world relevance result, or professional editorial certification.
The production path needs matching measured speech chunks; current
eSpeak without chunks remains unchanged.
No deployment, paid APIs, artifacts, publication or main promotion.

### Verified local B-roll at measured detail beats (2026-12-24)

Parent 673528732edc802900ff5d499b07d4162fc5b341; main
0449bb696a31e2c9716cff2048fc474434896ea9. Parent storage-free CI
51507849553 and documentary preview 51507849602 both completed
successfully.

The existing measured context-to-detail edit can optionally use a
second independently verified moving source instead of a crop of the
first. Set CREATOR_LOCAL_BROLL=1 with CREATOR_LOCAL_MEDIA configured
and the existing offline semantic verifier. Off by default; local
only, no new remote provider calls. Reuses the existing explicit
two-chunk framing intent, scene duration and per-render proposal limit.
The secondary source must be a distinct operator-curated CC0 or
CC-BY-4.0 MP4 with attribution metadata, adequate source duration
and resolution, accepted subject and detail-clause evidence on three
decoded output-aspect frames, and different SHA-256 from the primary.
At most two eligible local candidates per proposal; identical-byte
aliases and already reserved identities cannot be selected. Only the
verified local snapshot is encoded. If no second source passes,
the existing verified same-source detail cut is still considered.
If the optional B-roll encoding fails or its video timing is invalid,
the original verified wide edit is retained; no secondary credit or
reservation is recorded. Audio is mapped exclusively from narration,
the cut is excluded from motion-credit sampling, and exact expected
video frame count is checked. Source identity and hash, independent
semantic evidence and timing are retained in clip metadata. Both
primary and secondary source identities participate in clip-level
diversity; existing approved versions remain immutable. The exclusion
list cap grows to 60 identities for at most 30 scenes with two sources.

Actual 360p before/after tests across rotor and glacier topics with
synthetic moving-video fixtures, fixed test tone and stubbed pixel
semantic gate: center decoded RGB before/after boundary (2.5s / 4.5s)
was (253,0,0) -> (253,0,0) same-source detail edit, versus
(253,0,0) -> (0,0,254) admitted B-roll. Both rejected and reserved
secondary sources retained primary-source pixels. Duplicate-byte
alias was rejected; the second candidate was independently admitted.
Two source credits only on successful B-roll, 210 frames, identical
decoded PCM SHA-256 and SRT sidecar, fully decoded assembled previews,
no temporary B-roll files retained. Forced optional B-roll encoding
failure restored the original wide shot without crediting the attempted
secondary. Secondary identity collision regressions preserve approved
versions and select distinct cached alternatives where eligible.
These fixtures demonstrate actual distinct-source insertion, not live
footage relevance, Kokoro output or professional editorial quality.
Currently requires curated footage and measured chunks; existing
eSpeak-only generation remains unchanged. No new assets from external
sources, paid APIs, deployment, publication or main promotion.

### Verified external B-roll discovery (2026-12-24)

Parent 338126a07c516615ee0e0adcf9983d28205d5000; main
0449bb696a31e2c9716cff2048fc474434896ea9. Parent storage-free CI
51515467397 and documentary preview 51515467359 completed successfully.

Local adaptive context-to-detail editing can optionally discover a
secondary video via the existing strict Commons search path, with
CREATOR_COMMONS_BROLL=1, CREATOR_COMMONS=1 and
CREATOR_COMMONS_VERIFIED_SEARCH=1 and an offline verifier configured.
Curated local B-roll retains priority when enabled; otherwise one
optional subject-anchored secondary search (no retry) uses words from
the detail clause, binds the full second clause using the existing
shot key, and reuses the shared primary search instance. It must leave
a search for each future primary scene when feasible, and it cannot
reserve more than 16 MiB per secondary lookup or more than half the
currently remaining byte budget when future primary scenes remain.
Existing render-wide search/byte caps still apply. Previously used
source identities and canonical file titles are excluded before
reservation. At most two eligible remote candidates per proposal;
no search when opt-in, verifier, measured framing intent, or budget
is absent. No changes to existing primary provider ranking or lazy
retry state.

Only existing official Commons metadata with supported rights,
attribution, restrictions absent, canonical original URL, declared
size and provider SHA-1 can authorize the byte download. The same
strict download validates actual size and SHA-1, computes SHA-256,
and the secondary snapshot must differ from primary bytes. Local
file-only probe and three sampled output-aspect frames independently
verify source geometry, complete secondary duration, subject and
spoken clause. Secondary metadata retains provider SHA-1, actual
SHA-256, rights provenance, shot key, bytes and credit. Rejected
candidates never earn a credit or reserve a timeline identity.
Missing or rejected B-roll falls back to the previous verified
same-source detail edit/wide shot; the existing exact-frame-count
guard and encode-failure recovery remain. No new TTS, no music,
no cloud or approval changes. Existing clips remain immutable.

Controlled provider replay with synthetic 1280x720 moving footage,
fixed test-tone narration and stubbed semantic acceptance. Rotor and
glacier each rendered four complete 360p previews: baseline,
accepted secondary, wrong provider checksum, semantic rejection.
Decoded center RGB at 2.5s -> 4.5s was (253,0,0)->(0,0,254) for
valid secondary and (253,0,0)->(253,0,0) for every other path.
Each optional attempt used one additional search and one download;
the restricted page was rejected before acquisition, primary source
was not downloaded twice, the accepted secondary had correct SHA-1
and SHA-256, exact 210 frames, and two credits only on success.
All assembled previews fully decoded; decoded PCM SHA-256 and SRT
sidecars remained identical. Reservation tests confirm one search,
canonical source exclusions, independent detail shot binding,
future-search preservation and optional byte cap. These are replayed
provider tests, not a live network or real-world semantic-quality claim.
No paid service, deployment, artifact upload, publication or main
promotion.

### Opt-in clause-level narration and visual direction (2026-12-24)

Parent a74cd3f69c81ea0144fa6b4b1552124e0676a000; main
0449bb696a31e2c9716cff2048fc474434896ea9. Both parent workflows
passed: storage-free CI 51526663637, documentary 51526663583.

Set CREATOR_MEASURED_BEATS=1 for the local adaptive production path.
The default, strict media/graphics, legacy storyboard and cloud paths
remain unchanged. The deterministic planner preserves a complete
punctuated two-beat sentence within 30 words/240 characters rather
than cutting it after 16 words, and prefers distinct short labels
anchored at the first spoken words of each beat. It never adds or
rewrites narration. Cue-aware punctuation planning recognizes up to
three clauses in an existing scene, including explicit chronological
or contrast cues, semicolons and an explicitly stated wide/detail
pair. Lists, very short clauses, ambiguous framing and excessive
splits remain on the original path. This is limited English-language
direction, not independent creative reasoning or sentence parsing.

The existing selected narration backend (including the same Kokoro
pipeline object when configured) synthesizes each eligible clause
separately. This is opt-in because separate utterances can affect
intonation and pauses. Measure exact WAV sample counts and concatenate
unchanged, matching mono 16-bit PCM, bounded to three clauses and
30 seconds; reject invalid, inconsistent, truncated, silent or
very short audio. If any proposed clause fails, discard all temporary
audio and call the original whole-scene TTS, preserving its native
timings. Existing captions, animation timing, overlays and explicit
wide-to-detail/B-roll gates consume the resulting complete duration
map. This is not word-level alignment. No new voice model, media
provider, music, or cloud resource. Eligible opt-in clip fingerprints
change because narration generation itself may change; prior versions
are preserved and cannot silently masquerade as the new profile.
Other scene fingerprints are unchanged. Eligible fallback versions
require explicit re-render if the operator wants to retry synthesis.

Controlled script-to-preview integration for water and garden used
the existing test audio fixture and a stub TTS adapter returning
actual PCM slices (baseline: the exact same concatenated source).
Six fully decoded 360p exports, one clip per topic and mode
(baseline, measured, forced failure). The second schematic beat
moved from 2.0s to 3.0s, with decoded center-region RGB mean absolute
difference at 2.65s / 3.75s of 6.48/1.08 and 6.46/1.05 respectively;
forced fallback matched baseline mid-beat pixels exactly (MAD 0.0).
Decoded PCM hashes unchanged, duration delta <=0.05s, measured
caption audit, no automatic approval or residual clause files.
Separate tests cover exact raw PCM concatenation, atomic failure,
context/detail intent, conservative splitting, isolated fingerprint
change and long sentence preservation. Existing measured visual beat
suite and default planner regression passed. The real installed eSpeak
adapter test is in CI; local eSpeak and Kokoro are unavailable, so
actual voice naturalness, live footage and editorial quality remain
unverified. No artifact uploads, paid service, deployment, publication
or main promotion.

### Narration-grounded quantitative visual direction (2026-12-24)

Parent 496b272889f4d4c7c6a9d3ad9b2aeb18225b28b3; main
0449bb696a31e2c9716cff2048fc474434896ea9. Parent storage-free CI
51532819874 and documentary preview 51532819780 completed successfully.

The local adaptive comparison renderer can now automatically choose
a quantitative chart instead of two kinetic text cards. Enable
CREATOR_QUANT_COMPARE=1. No new scene schema, provider, model,
external assets or narration edits. A conservative anchored parser
requires two distinct named subjects, the same explicit predicate,
the same supported unit spelling and one bounded nonnegative
number per clause, joined by an explicit comparison connective.
Approximate, negated, ranged, mixed-unit, multi-value and structurally
ambiguous statements retain the prior text comparison. Both zero
values, percentages above 100 and quantities above one million
are rejected. No conversion, extrapolation, inferred metric,
or independent fact verification is claimed.

The original graphic and caption path stays available. Actual
chart animation draws two equal-length tracks on a common zero
origin and uses the spoken maximum as the endpoint, with exact
labels and values, and grows each proportional bar at its audible
clause onset (measured chunks where available, otherwise the existing
estimated schedule). The other row remains hidden until its beat.
The shared native-resolution FFmpeg encoder caps temporary frames
at 360 and cleans them. Render/evidence failure restores the existing
text comparison, without marking an unsuccessful chart as applied.
Local adaptive comparison only; strict, cloud and legacy scenes
unchanged. The opt-in changes eligible clip fingerprints so existing
versions stay immutable without silently satisfying the new visual
profile. Noneligible clips retain their fingerprints.

Controlled script-to-preview tests across two unrelated topics and
formats (pumps landscape, tanks vertical), using identical reused
test audio fixtures, decoded proportional bar widths at 2.5s and
3.75s: 256/0 -> 256/512 pixels for 20 vs 40 watts, and
72/0 -> 72/288 pixels for 12.5 vs 50 liters. Both charts reveal the
second value at measured 3.0s. Baseline and accepted exports plus
one forced chart failure fully decoded, caption audit passed,
identical decoded PCM hashes and SRT bytes, unchanged duration
within 0.05s. Forced failure restored the text comparison, with
the same decoded frame hash at 3.75s. Vertical frame inspected
for clear labels, aligned scale and caption separation. Tests
also cover parser rejections and fingerprint isolation. These
are exact authored illustrative values and test audio, not
verified real measurements, actual Kokoro or editorial acceptance.
No paid services, cloud deployment, publication, artifact upload
or main promotion.

### Conditional state-change visual direction (2026-12-24)

Parent 3d5bc99ee2f4d2e51d06bada8dc669c41df90cee; main
0449bb696a31e2c9716cff2048fc474434896ea9. Parent storage-free CI
51561451622 and documentary preview 51561451745 completed
successfully.

Enable CREATOR_CAUSAL_DIRECTION=1 on the local adaptive path. The
renderer may now choose a state-change schematic rather than
kinetic text when the supplied narration explicitly says
"When [trigger], [subject] expands/contracts/rises/falls."
This is a bounded English conditional parser, not factual
verification or an inferred causal mechanism. It rejects negation,
uncertainty, compound alternatives, quantities, other actions,
extra clauses and malformed delimiters. The chart route, existing
authored motion, strict graphics, stock routing and cloud paths
remain unchanged. This treatment applies only when an adaptive
standalone fallback is selected; admitted media is still preferred.

The original PCM and timing pipeline are unchanged. Where both
CREATOR_CAUSAL_DIRECTION and CREATOR_MEASURED_BEATS are enabled,
the existing clause-synthesis path can additionally recognize these
explicit conditional pairs, subject to its existing bounds and
fallbacks. Otherwise the existing measured or estimated label
schedule is used. The trigger is displayed before the consequence;
at the consequence beat a pulse marks the transition of a symbolic
body whose radius or vertical position changes in the explicitly
spoken direction. A dashed starting contour is retained once motion
begins to expose the relative change. No invented units, scale,
physical models or literal simulation; the graphic is explicitly
labelled schematic/not to scale. Renderer failure or an unrenderably
short beat falls back to the original visual. Temporary frames are
bounded to 360 and cleaned. Source metadata records the literal
phrases, conditional mode, chunk schedule and applied/failure state.
Only eligible opt-in clips acquire a new visual profile fingerprint;
old immutable versions are retained. Existing approval rules apply.

Actual script-to-preview controlled comparisons used the same
existing fixed two-part test audio fixture throughout, with first
3 seconds and second 1 second. Four unrelated subjects, landscape
and vertical, baseline and new treatment, plus forced failure:
balloon expansion, cooling metal contraction, float rise and piston
fall. The tests measure the colored body's decoded width or vertical
center at 2.5s and 3.8s and require the intended direction with
stable unaffected coordinates. All exports are fully decoded; the
PCM hashes, SRT bytes and duration are checked against baseline;
forced failure restores the exact baseline decoded frame.
No automatic approval, real-world claim verification, professional
editorial certification, paid API, deployment, artifact upload or
publication. The schematic is intentionally abstract and requires
further illustration and creative-direction work.

Final measured decoded geometry on the four state tests:
balloon width 62 -> 94 px (center Y 165.5 unchanged);
metal width 94 -> 62 px (center Y 294 unchanged);
float center Y 338.5 -> 255.5 px (width 58 unchanged);
piston center Y 143.5 -> 190.5 px (width 58 unchanged).
Nine full previews in the final run passed, with matching PCM/SRT
and fallback frame checks. Three new test methods, three existing
quantitative-direction methods and two speech-planning/fingerprint
regressions passed locally; Python compilation passed.

### Persisted integrated creative direction (2026-12-24)

Parent 65aa001d4fa0d89a09ee6a7a80aa8d1927c13e23; main
0449bb696a31e2c9716cff2048fc474434896ea9. Both parent workflows
passed: storage-free CI 51566671281, documentary 51566671352.

The local scene-plan compiler now accepts the optional, exact value
`direction_profile: "integrated_v1"`. From an authored script:

```sh
python -m creator_studio.production --title "Your title" --script script.txt \
  --workspace work/project --resolution 360 --tts kokoro \
  --direction-profile integrated_v1
```

The same value can be passed to the local `plan_script` /
`produce_script` functions or included in a validated v1 scene plan.
It is saved with the plan and passed explicitly to the existing
speech, quantitative, conditional and native schematic components.
No environment mutation or separate renderer. Local adaptive clips
use measured clause synthesis when supported, validated proportional
comparisons, explicit conditional state changes and bounded native
Blender motion where the planner has identified an existing supported
mechanism. Native failure/unavailability retains the 2D schematic.
Profile selection is opt-in, and unknown values and cloud requests
are rejected. Unprofiled and strict scenes retain the previous
behavior and individual environment switches.

Visual routing deliberately prioritizes narration-grounded comparison,
conditional and explicitly authored motion graphics in this profile,
rather than searching for a generic shot that may not demonstrate
the relationship. Plain action and other adaptive process scenes retain
the existing verified-media-first routing when stock is separately
enabled. This tradeoff may skip good real footage for a mechanism:
there is no visual semantic ranking of competing finished styles yet.
The profile never authorizes stock, external acquisition, a model
download, new resources, music, or automatic approval. Existing
stock/semantic checks, budgets and fallbacks still govern acquisition.
The clip fingerprint binds only eligible profile behaviors, including
the changed explainer routing and native renderer availability, not
the project-wide name. Other versions retain their identity; no
approved file is overwritten.

The production report includes a per-scene direction review comparing
the intended standalone treatment with the actually selected media,
including any fallback and measured-speech evidence. It also lists
actual composition-method counts. This is an execution audit, not
a score of artistic merit or a substitute for operator review.

Actual integrated benchmark: two unrelated scripted mini-films,
water systems (landscape) and railway engineering (vertical).
Each consists of four independently rendered clips: admitted local
synthetic video through the existing pixel-admission path (stubbed
semantic scorer), one native Blender rotation (gear pair/spoked
wheel), one narrated conditional state change (rise/contraction),
and one proportional same-unit comparison. No new music or network
asset fetch. A controlled existing PCM fixture is returned as full
speech or exact clause slices by a stub TTS adapter; the new
profile's measured synthesis is actually executed, with 3.0-second
second-beat timing on the conditional and comparison. Both complete
360p exports decoded at 16.421 seconds; four clips per film, one
local fixture credit, no attempts to acquire media for the three
explanatory clips, measured caption audit, no approval. The two
repeat productions reused the exact selected versions with zero
clip renders. Actual native rendering and integrated checks took
approximately 314 seconds locally for both films and repeat audits;
not a Full HD performance benchmark. Sampled assembled frames
were visually inspected for the landscape film. Fixture footage
is a test pattern, not actual relevant footage; this is not a
professional editorial benchmark or verified neural narration.

A separate full integrated fallback test makes Blender unavailable
and verifies a decoded 2D rotation and explicit fallback status.
The report normalizes legacy "unknown" composition metadata to
the actual stock media kind, rather than claiming an unknown
treatment. Contract round-trip, cloud rejection, strict and
unaffected clip fingerprint isolation, old schema, speech,
rotation and quantitative regression checks passed. No paid
services, deployment, artifact uploads, publication or main
promotion.

Final code was also exercised with Blender unavailable across both
complete mixed films: both decoded at 16.421 seconds with actual
method counts of one local stock fixture, one schematic rotation
(2D), one conditional graphic and one quantitative graphic each.
The execution review exposed the stock media kind and explicit
native fallback, and repeated production reused selected versions.
This two-film fallback run passed in 73.204 seconds including
repeat audits. The separate single-clip native-unavailable test
also passed.

### Local recorded narration (Scene Plan v1)

The local operator can pin an authorized, pre-recorded narration WAV to
any scene by adding `narration_asset` to its normalized plan. Set
`CREATOR_NARRATION_ROOT` to a trusted local directory; supply a simple
WAV basename and the lowercase SHA-256 of its exact bytes. For example,
the following asset describes two contiguous phrases in a 24 kHz,
four-second recording (replace the digest with the actual file hash):

```json
{
  "file": "scene-01.wav",
  "sha256": "<actual 64-character lowercase SHA-256>",
  "chunks": [
    {"text": "When water flows in,", "samples": 72000},
    {"text": "the float rises.", "samples": 24000}
  ]
}
```

Chunk texts must exactly cover the normalized scene narration, and sample
counts must sum to the WAV frame count. Without chunks, captions and
graphic cues use estimated timing within the recording. With chunks,
the existing timing consumers use the supplied phrase boundaries, not
verified word alignment. The recording is read once, bounded to 4 MiB,
hash-checked and restricted to regular non-symlink mono PCM16 WAVs
at 16–48 kHz and .65–30 seconds. Missing, mismatched, malformed files
fail closed; no substitution with synthesized narration. All-recorded
projects need no TTS model; mixed projects retain their configured
engine for unrecorded scenes. A changed digest or timing map invalidates
only that scene's cached versions. Previously rendered immutable
versions retain their original audio and evidence. Local-only; cloud
admission rejects the field. Do not expose the trusted directory or
local production interface to untrusted users.

An actual two-clip 360p test using existing controlled audio fixtures
produced and decoded an 8.221-second conditional/quantitative preview,
with second visual beats at 3.0 seconds, measured encoded caption audit,
and zero new renders on repeat. Tests check exact file digest, safe
basename, symlink rejection, missing file, incorrect sample counts,
cloud rejection, source immutability and isolated cache identity. This
is a technical audio-ingestion benchmark, not evidence of the spoken
text, recording rights, voice quality or alignment accuracy. These
require operator review; no professional-quality certification or
automatic approval.

### Caption-safe chapter transition preview

Parent candidate `d283dd93897df654bbbc7b8e292b7762cbbee5b9` passed
Storage-free CI 51666753393 and Documentary preview 51666753510.

Scene Plan v1 now accepts the optional local-only project field
`"assembly_style": "chapter_dip_v1"`. Use it on a normalized plan
or pass `--assembly-style chapter_dip_v1` to the scripted production
CLI. It does not enter individual clip input fingerprints. New local clip
versions retain a hash-pinned, video-only, caption-free plate (remuxed
from the existing uncaptioned render; no new video encoding at clip
generation). This adds local disk usage, bounded by the existing version
and workspace admission limits; no remote artifacts are introduced.
Legacy clip versions without plates remain valid and fall back to
ordinary hard cuts, explicitly reported, without forced regeneration.
A missing or changed *declared* plate is an integrity failure.

The assembly policy chooses a short (0.20 s on either side), non-overlapping
dip only at a scene-opening explicit topic-change cue (e.g. "Turning to",
"Now let's turn to", or "On a different topic"). Ordinary continuation
cues such as "Then" and "Next" stay hard cuts. At most five dips are
planned, and scenes under two seconds are excluded. This is a conservative
heuristic, not a semantic editor or an automatic quality approval.

The preview renderer applies the visual effect on the clean plates,
then burns the *combined* shifted captions once. The audio is remuxed
from the baseline hard-cut assembly, with payload and packet timing
checks; video frame count, start, duration, full decode and resolution
are checked as well. The caption timing and text are unchanged.
No footage overlaps or is shortened; no synthesized audio or music is
added by this feature. Review records distinguish actual applied dips
from retained cuts and reasons. The existing default stream-copy path
remains unchanged. Transitioned previews are deliberately not final
approved exports: remove the assembly style for the existing
operator-approved hard-cut export pathway. A separate assembly
approval workflow is still needed before transitioned final exports.

Actual three-scene 360p comparison: a local controlled narration
fixture, baseline and transition preview of 12.321 seconds, three
cached versions reused with zero new clip generation. Decoded
before/after samples demonstrate luminance reduction only near the
authored transition and the ordinary hard cut remains intact. The
caption file, encoded audio payload, and frame count are preserved.
This establishes technical behavior, not professional cinematic
quality or narration naturalness.

### Transition portability correction and shared visual theme

Parent e9c9685c8b23bfbceafef5f6ccd5ab5cad583b1e: Documentary
preview 51671705364 passed. Storage-free CI 51671705348 failed one
test (333 passed, 12 skipped): FFmpeg on the runner generated 121
captioned frames vs 120 clean frames per scene. The assembly guard
correctly refused the inconsistent 363-vs-360-frame export.

Assembly now reconciles each clean plate to its reviewed clip frame
count, at most two frames of tail cloning or trimming, in temporary
files only. Larger discrepancies remain errors. The original clip
and recorded narration remain immutable; the output still requires
an exact total frame count and unchanged audio payload and packet
times. A regression test artificially supplies one fewer clean frame
for every scene, independent of the local FFmpeg version. Frame
adjustments are exposed per selected clip in the preview result.

The optional local Scene Plan v1 field `visual_theme` selects either
`midnight_teal` or `graphite_amber`; it can also be set with
`--visual-theme` on the production CLI. Theme values are fixed internal
palettes, not executable inputs. They coordinate background gradients,
semantic accents, text and panel colors across kinetic typography,
quantitative comparisons, causal diagrams, 2D schematics, authored
graphic plates and small overlays. Caption styling follows the same
palette, including on the transition path. Native Blender materials
and admitted source footage are intentionally not recolored. The
per-scene review identifies caption/graphic coverage, and does not
certify visual quality or media fidelity. The default legacy
appearance and clip identity remain unchanged. A theme change
invalidates affected clip versions (including footage clips because
their caption appearance changes), while identical theme/input
combinations reuse rendered clips.

Local validation: the forced three-clip one-frame mismatch produced a
fully decoded 12.321-second transition preview, with unchanged audio
packet timing, encoded payload and combined SRT. The themed
three-clip landscape preview also decoded at 12.321 seconds:
kinetic narration, conditional rise and proportional comparison.
Decoded corner samples from all three scenes matched the selected
warm graphite base within encoding tolerance. Repeat production
used zero new clip renders. Recorded-narration regression produced
its 8.221-second preview. These controlled audio fixtures are not
professional narration or an artistic quality certification.

### Narration-bound editorial pacing

Parent candidate 7ef129b5b8f7be43aecce6dbb8aaac14921f978c:
Documentary preview 51731004462 passed; full Storage-free CI
51731004532 had 334 passed, 12 skipped and one failure. The transition
regression passed; the remaining failure was the legacy neural-pipeline
title-card mock accepting only positional arguments. The legacy renderer
now supplies the optional theme keyword only when a theme is configured.
A model-free regression reproduces that exact call signature.

Scene Plan v1 accepts the optional local-only
`"pacing_style": "editorial_beats_v1"`; production CLI support is
`--pacing-style editorial_beats_v1`. It changes the composition of
otherwise generic kinetic typography only, rather than replacing admitted
footage, native 3D, explicit schematic motion, comparisons or causal
graphics. The labels must be existing ordered literal narration phrases.
Explicit cues select an overview framing, detail-focused tighter typography,
interrogative opening, or takeaway panel. Other beats are quiet statements.
Entrances settle quickly (at most 0.42 seconds and at most 24% of a beat),
then hold. A scene with any beat shorter than 0.65 seconds or with no cue
retains the ordinary layout. No semantic correctness, physical camera
motion, or professional editorial quality is certified. Pacing follows the
existing label schedule, including estimated timing when no valid measured
chunk map is available; it is not verified word alignment.

The selected pacing policy participates in clip fingerprints only for
possible affected adaptive fallback scenes with explicit cue phrases or a
question. Other clips remain reusable. Per-scene actual pacing evidence
records the applied layout, start, end and entrance timing; project preview
review identifies applied vs unchanged clips. The feature uses the current
project palette and safe display regions.

Actual two-scene landscape preview (8.221 seconds) with existing
controlled PCM test material: baseline vs directed overview/detail and
detail/takeaway compositions. Measured chunk boundaries place the second
beat at 3 seconds. Decoded frame differences verified actual composition
change, a stronger detail panel, and a settled hold. SRT bytes were
unchanged, and repeat preview production rendered zero new clips. The test
audio is not professional narration, and the layout is not a replacement
for footage or literal visual reconstruction.

### Selective verified-footage motion recovery

Parent candidate a4e460a5cc3291755d1d070c56de3a5648fe83ed passed
Storage-free CI 51735878755 and Documentary preview 51735878659.

Scene Plan v1 now supports optional local-only
`"quality_profile": "motion_recovery_v1"` (production CLI
`--quality-profile motion_recovery_v1`). This is selection policy,
not a clip render setting, so existing scene fingerprints are unchanged.
It honors the existing stock opt-in and semantic acceptance; it never
turns on stock discovery itself. It only considers unapproved,
single-source admitted stock footage with adequate decoded frame sampling,
passing audio and no blocking review issues; stills, authored graphics,
multi-source edits, missing evidence and approved versions are excluded.

When localized motion candidate screen-time fraction is at most 0.15,
one alternate version is rendered excluding the incumbent asset and
already-used source identities. A replacement must remain admitted moving
footage with passing review/audio, achieve at least 0.40 motion fraction
and improve by at least 0.25, preserve the exact caption hash, video
duration within 0.10 s, encoded narration payload and narration packet
timestamps. The original remains reviewable even if an alternate passes.
No automatic approval or aesthetic/semantic certification is inferred
from the motion proxy. The normal version selector excludes unapproved
quality-recovery trials: turning off this policy or explicitly approving
the original preserves ordinary selection behavior. The diversity
selector also does not automatically admit a rejected quality trial.

A fingerprint-specific exclusive reservation under
`quality-attempts/<scene-id>/<input-sha256>` precedes the trial, so even
a failed or interrupted worker cannot cause unbounded retries on repeat
production. The immutable candidate records its originating version; a
repeat evaluation can reuse that trial rather than render again. No
deployment or remote artifacts are involved. The one-extra-attempt rule
can also exhaust the existing diversity retry budget for that scene;
this is intentional to keep resource consumption bounded.

Actual local benchmark used existing controlled video fixtures and a
stub semantic scorer (not real-world footage), with an existing
controlled PCM narration fixture. The static admitted fixture scored
0.0000 and the moving candidate 0.8537 on the decoded localization proxy.
Only one selected clip needed a new version; the second clip stayed
unchanged. Encoded narration packet order/timing and payload, combined
SRT and full export decode passed. Repeat production used zero new
renders, and explicit approval of the original preserved that version.
This is a technical recovery test, not a proof of natural narration,
subject movement semantics or publishable quality.

### Unified editorial production profile and selected-export receipt

Parent candidate 582a225b5c0ee0f059405a8dc0bf34db8bc400f9 passed
Storage-free CI 51746841007 and Documentary preview 51746840926.

Use one persisted, optional Scene Plan v1 setting,
`"production_profile": "editorial_v1"`, or the script production CLI:

```sh
python -m creator_studio.production --title "Your topic" --script script.txt \
  --workspace ./work --format landscape --resolution 720 \
  --production-profile editorial_v1
```

This local-only bundle resolves integrated narration/visual direction,
midnight teal art direction, editorial beat pacing, bounded motion
recovery and chapter-dip preview assembly. It does not enable stock
discovery, Kokoro, paid services, optional music, or new model downloads.
Configure those capabilities separately where supported; recorded narration
assets remain supported. Explicit supported setting values (for example
graphite amber) override the profile's corresponding defaults. Normal
per-feature availability and acceptance guards remain in force. The
expanded settings are persisted in production-plan.json; equivalent
explicitly configured scenes retain the same clip fingerprints. To use
approved hard-cut assembly, remove both the profile marker and assembly
style from a copy of the expanded plan; approvals remain mandatory.

production-result.json includes a production_review receipt referencing
the actual selected clip versions and matching immutable review hashes,
not discarded trials. Each scene records actual narration engine/timing
evidence, visual composition, theme, applied pacing, recovery selection,
incoming transition, and render count. The receipt reports missing or
mismatching evidence, literal caption content loss, caption timeline and
audio audit issues, duplicate visual candidates, and existing presentation
proxies. The literal SRT comparison ignores whitespace/line wrapping and
uses the existing caption sanitization; it does not establish spoken-word
alignment or rendered glyph quality. Technical attention and editorial
review remain separate. No status implies release readiness, publication
or human approval.

An actual four-scene 360p landscape integration test produced a 16.421 s
preview using controlled local footage, existing PCM test narration and
stubbed semantic admission: weak-to-strong footage recovery, directed
detail typography, causal animation, quantitative comparison, and a
chapter dip. Complete FFmpeg decoding, caption text coverage, audio audit
and selected-version evidence passed. Repeat production rendered zero
new clips and retained selected versions. New immutable clip records carry
a generation timestamp so equal-priority fallback selection uses creation
order rather than random UUID ordering; legacy records retain their prior
ordering. This demonstrates cross-module
operation, not real-world semantic accuracy, professional narration or
publishable quality.

### Explicit part/whole visual composition

Parent candidate fe1488777e110d2fdff6934faf7c62c7342c3733 passed
Storage-free CI 51761141335 and Documentary preview 51761141333.

Integrated direction (including editorial_v1) now recognizes a bounded
affirmative single sentence of the form "A report consists of a summary
and an appendix" or a three-item explicit enumeration. It chooses a
part/whole diagram rather than generic narration typography or unverified
stock. The subject and item labels are literal spoken phrases; ambiguous,
negated, quantified, multi-clause, duplicate/overlapping labels and
unsupported lists are conservatively excluded. Strict stock, explicit
authored motion, comparisons, and non-integrated plans are unchanged.
Only eligible adaptive clip fingerprints change, through the existing
integrated explainer route identity.

The renderer builds a container with two or three equal-size symbolic
cards. It reveals each card at the existing narration schedule and
settles its accent line without inferred physical positions, proportions,
arrows or motion. Landscape uses a horizontal composition; portrait
uses a vertical stack. The lower caption area remains clear. Timing
uses measured chunk boundaries when available, with word offsets
estimated inside a chunk, or estimated narration offsets otherwise.
Every component needs at least 0.5 seconds of screen time. If the timing
or renderer fails, the existing graphic fallback remains and the
direction and production reviews explicitly report failure, not success.
The rule is not semantic understanding, a physical illustration, or
independent claim verification.

Local actual renders on two unrelated scripts produced 4.121-second
previews at 360p (landscape report and portrait network), using existing
controlled PCM narration fixtures. Decoded frames verified new card
appearance (mean RGB differences 37.73 and 31.69 in the last-card
region) and a settled prior card. Full decoding, unchanged decoded
narration hashes, caption bytes and literal caption content, selected
review evidence, zero repeat renders and a forced failure fallback
passed. These are technical composition tests, not artistic validation
or professional narration.

### Decoded component reveal audit and selective repair

Parent candidate e847c68777c1262e1ddf425485de9dd5d75df934 passed
Storage-free CI 51764457066 and Documentary preview 51764457075.

The local integrated component treatment now has a scene-level pixel
audit independent of the renderer's success flag. It samples the
immutable caption-free video plate before and after each declared
component reveal, using the exact intended card region on a bounded
160x90 or 90x160 RGB sample. The two or three reveal pairs are constrained
to the supplied schedule and a 15-second cumulative decode budget. A
candidate change requires mean RGB difference at least 3 and at least
8% of pixels changing by 12 or more in any channel. Missing or invalid
timing, decode or plate evidence is unavailable rather than proof of
failure. Captions do not contribute to the proxy. A measured missing
reveal is a review finding, not a blocking semantic or aesthetic verdict.
This check does not perform OCR, verify the label, detect all premature
reveals, or assess arbitrary video compositions.

The existing editorial_v1 selection policy may make one additional
immutable render per exact input fingerprint only after a measured
missing reveal in an unapproved selected component clip with passing
audio and matching review/clean-plate hashes. A replacement must
restore every expected reveal, be technically reviewable and preserve
caption bytes, duration within 0.10 s, encoded narration payload and
packet timing. A reserved on-disk attempt survives failures; repeated
production re-evaluates the cached trial and does not render again.
Rejected trials are excluded from ordinary selection, as are successful
trials when this policy is disabled. Explicit operator approvals remain
authoritative. No other scene is regenerated and no new model, service,
music, media search or publication is introduced. The selected review
receipt binds the clean-plate hash and includes measured beats and
recovery outcome.

Actual controlled fixture test: the renderer claimed a two-component
report diagram but its video was frozen after the first reveal. The
first target region changed by 33.731 mean RGB; the second changed by
0.0. The audit detected 1/2 reveals, and one actual repair rendered
2/2, preserving narration payload/timestamps and SRT, with the other
scene unchanged. Repeat production reused the repair with zero new
renders; disabling the profile or approving the original retained the
original. Separate actual landscape and portrait diagram tests pass;
a failed worker consumes the reserved budget. These are bounded
technical diagnostics only, not a certification of professional quality.

### Decoded quantitative and causal composition geometry

Parent candidate 1a409050b57f9aca4a11ed9eb62e0c2b5d3bf6af passed
Storage-free CI 51769185104 and Documentary preview 51769185183.

Integrated local direction now extends the existing clean-plate
composition audit and editorial_v1 bounded repair policy to numeric
comparison and conditional-state graphics. The clip bytes, plan and
fingerprints do not change for this evaluation-only upgrade. The
existing selected receipt includes method-specific measured geometry.

For a two-value same-unit chart the audit reads literal expected ratios
from the validated scene, independently samples two decoded RGB frames
before and after the second narrated beat, and checks the colored
bar prefix and backing track on three central scanlines per row.
The track distinguishes an intentional zero-valued bar from an absent
row. Prefix mismatches above 4% of sample width (minimum two pixels),
missing tracks, or a materially premature second track are review
candidates. A positive value below two sample pixels or an insufficient
settled timing window is unavailable evidence, not a failed chart.
This is not OCR, exact numeric validation at arbitrary resolutions,
nor verification of the narrated factual claims.

For causal animations, the same two bounded samples estimate the
accent-colored schematic body's bounding geometry, excluding the top
trigger and bottom labels. The audit checks both symbolic endpoint
poses and signed vertical or width change for rise, fall, expansion
and contraction. These are dimensionless renderer-layout checks, not
physical simulation, object recognition or real-world causality.
Both methods use 320x180 or 180x320 RGB frames, theme-aware color
tolerances and the existing 15-second decode budget. Legacy opt-ins
without integrated direction are unchanged. Missing clean-plate,
timing, or decoder evidence cannot trigger repair; explicit preferred
treatment failure still needs review. The candidate must pass the same
audit method and every expected check, as well as the pre-existing
caption, duration, narration packet and immutable evidence guards.
Only one reserved repair per fingerprint and no automatic approvals.

Actual controlled landscape fault test: a 20/40 comparison was encoded
with a 0.75 first bar instead of 0.50, and a float intended to rise was
encoded falling by 23.5 sampled pixels. Both were detected despite
success metadata. Two actual selective repairs restored the first bar
to 0.50 and the float displacement to -23.5 pixels, while an unrelated
scene was unchanged. Repeat production rendered zero new clips and
selected the same versions. Separate real portrait graphite-amber
renders passed the zero/full bar check and all four causal pose checks
(width +16/-16 pixels and center-y -41.5/+41.5 pixels); insufficient
settled timing was correctly unavailable. The unified four-scene
production-profile regression also passed. These are fixture-based
technical checks, not professional editorial quality certification.

### Selected adjacent generic composition variety

Parent candidate 85bb2f7f9414a8514b950a5faf563b6a8e29a5ed passed
Storage-free CI 51773757131 and Documentary preview 51773757152.

Integrated direction now measures the horizontal focal position of the
opening settled text beat in otherwise generic, unpaced kinetic
narration graphics. It reads one bounded 160x90 or 90x160 RGB sample
from the immutable clean plate, excluding the header, caption area,
accent lines and darker panel fill. Theme-aware near-white pixel
centroid is a coarse framing proxy; it is not OCR, text correctness,
readability, subject tracking or artistic quality. Unavailable timing,
too few text pixels or a decode failure remains unavailable, not a
successful or failed measurement. The selected production receipt binds
the clean-plate hash and reports adjacent measured generic pairs, flags
similar framing candidates (horizontal gap at most .09 of frame width)
and records attempted variation.

For offline editorial_v1 projects only, two consecutive selected
unpaced centered graphics with measured similar framing can trigger
one asymmetric statement variation of the second clip. It preserves
the literal labels, timing, theme, title and caption-safe area but
replaces centered typography and underlining with a left-aligned
editorial panel and accent rail. Other methods, paced graphics and
explicit operator approvals remain unchanged. Stock-enabled projects
receive measurements and review findings only; this variation does not
rerun searches or substitute typography for admitted media.

This is a local selection policy, not an input fingerprint change.
The candidate is an immutable trial, excluded from ordinary selection
unless explicitly approved. It must have the requested variant on
actual render evidence, matching labels and beat schedule, passing
audio, matching file hashes, unchanged caption bytes, duration within
0.10 seconds and identical encoded narration packets and clock.
Its measured focal gap to the previous selected clip must be at least
.12, improve by at least .08, and move left by at least .08 from the
original. One reserved attempt per scene fingerprint survives worker
failure, and a cached trial is evaluated against the currently selected
neighbor rather than blindly reused. No approval is inferred.

Actual three-scene fixture renders in landscape and portrait verify
that two adjacent centered pairs become two differently framed pairs
by regenerating only the middle clip. Repeat production renders zero
new clips. Removing the selection policy restores the original
versions; approving an original preserves that version, and a failed
worker consumes its budget. The test uses controlled PCM test material,
not professional narration. This demonstrates a measurable
composition-variety improvement, not cinematic or semantic quality.

### Narrative-aware opening and closing compositions

Parent candidate 21fdde4cfbc2bdd5475ba1159733654faa07e4ef passed
Storage-free CI 51778208739 and Documentary preview 51778208788.

The editorial_v1 preview now records the selected scene order and
explicit opening/closing cues. On a multi-scene project, a short
single literal question in the first adaptive scene can serve as an
opening hook, and a short single explicit takeaway sentence (Remember,
In summary, The main point, Key takeaway) in the last adaptive scene
can serve as closing emphasis. Each is bounded to 4–13 words and
85 characters. No script rewriting, reordering, invented summary,
new narration, or automatic recommendation that a question is
necessary occurs. Middle scenes keep their existing routing and
rendering; comparison, authored motion and unsupported cues are
excluded. Single-scene projects are not assigned two roles.

For offline production only, the engine may create a separate
role-specific immutable variant from a selected unapproved generic
paced clip. The opening treatment displays the complete literal
question with a short accent entrance and holds it throughout that
scene. The closing treatment retains the preceding beat composition
and displays the complete literal takeaway in a panel beginning at
the last existing spoken-label beat; it is intentionally a recap
rather than a new fact. Both use caption-safe regions and the
existing visual theme. Stock projects remain review-only.

Before selecting any variant, a bounded caption-free decoded frame
check verifies its actual role-specific accent region and presence
of bright text pixels, not just renderer metadata. The source clip's
marker must be mostly absent (at most .20); the alternate must show
at least .65 occupancy and improve by at least .45, with text-pixel
evidence. Missing timing, decode or immutable plate evidence cannot
trigger automatic selection. This proxy is not OCR, proof of wording
visibility, audience retention, or professional artistic quality.
The existing immutable review binding, literal labels and beat
schedule, caption hash, duration tolerance, and encoded narration
payload/packet timestamps must be preserved. An exclusive per-input
reservation permits at most one trial; unapproved variants are
excluded from ordinary selection. A role changes when scene order
changes at the project level, not by rewriting the clip fingerprint.
Explicit approvals remain authoritative and no approval is inferred.

Actual three-scene landscape and portrait fixture productions selected
both bookend alternatives, retaining the middle component diagram
unchanged. Marker occupancy increased from zero to 100% at the
opening in both formats, and from zero to 100% landscape / 75%
portrait at the closing sample. Caption content, full decode,
zero repeat renders, policy removal, explicit approval and failed
worker budget checks passed. The selected receipt reports the actual
measured bookends and ordered body methods; unsupported or unmeasured
explicit cues require editorial review. The fixture uses controlled
PCM, not professional narration or a viewer engagement evaluation.
