# Integrated demo progress — 2026-12-14

Added optional local Remotion finishing to the existing Kokoro documentary CLI.
Run after installing the Python neural requirements and Remotion worker dependencies:
`CREATOR_REMOTION_FREE_LICENSE=1 python -m creator_studio.demo NEW_OUTPUT --finish`
Only opt in if eligible for Remotion's free license. The existing duration and visual
quality gate runs before finishing. Original final.mp4 is preserved; finished.mp4
is a separate local export. No uploads or deployment. Regression tests mock the
worker; real integrated neural rendering and private delivery remain unverified.

Added opt-in integrated CPU neural + Remotion CI, validating duration, codecs, Full HD and non-silent audio. Uses placeholder visuals only; no artifact retention. Previous standard CI passed (49298339800). New integrated run pending.

Integrated neural CI passed (49299090410); standard CI passed (49299090041). Added lazy visual provider fallback when local footage is exhausted, duplicated, unusable or a provider fails. No new media delivered; visual review remains pending.

Visual fallback CI passed (49301960311, 49301960307). Added finished-output loudness and true peak measurement; thresholds are diagnostic until real measurements are reviewed. No private video delivered.

Audio measurement CI passed (49304725728, 49304725699). Added Commons title relevance ranking and minimum source dimensions. This is lexical ranking, not semantic image review; no private demo yet.

Standard CI 49307067030 passed 69 tests, 5 opt-in neural tests skipped, after Commons fixture correction. Licensed preview workflow now triggers on its own main-branch changes and enforces finished audio quality. No artifact upload or private delivery claimed.

Licensed preview 49309127010 rendered 40.188s Kokoro Full HD, but all five visual acquisitions failed. Added bounded broader queries and provider rejection diagnostics; quality gate retained. Private output unavailable.

49312646791 failed: 24 candidates rejected by combined license/attribution gate. Split rejection reasons, normalize canonical license URLs, add bitmap and CC-BY-4.0 category search. No license policy expansion or private MP4.

49314964384 failed: 36 unsupported-license rejections, one MIME/host rejection; 70 standard and 5 neural tests passed. Expanded exact CC-BY license versions 1.0–4.0 (not NC/ND/SA), simplified demo subjects, and added bounded license diagnostics. Attribution and manual review remain mandatory. Independent provider and original assets still pending.

Added five original stylized technology concept images generated locally and selected through existing manifest pipeline. These are illustrations, not photorealistic footage; technical pass does not establish cinematic quality. Workflow uses temporary storage only.

49319017547 PASSED: finished.mp4 40.192s, 1080x1920 H264/AAC, 5,370,267 bytes, -16.59 LUFS, -4.21 dBTP. Five original illustrations, no warnings. Temporary runner output only. Corrected original illustration classification (previously licensed_photo); artistic and factual review still required.

224683f: documentary 49320658994 passed complete decode, 40.192s, 5,370,267 bytes, -16.59 LUFS, -4.13 dBTP. Standard 72 passed. Neural 49320658925 failed stale expected visual label; corrected test. No private delivery.

User authorized bounded GitHub video delivery. Repository verified public; upload remains disabled there. Manual opt-in private-repository-only upload, one day retention, 20 MB cap, final MP4 only, concurrency cancellation and temporary media cleanup. No visibility changes.

User explicitly approved temporary public access for this non-sensitive smart-glasses demo on 2026-12-14. One push with explicit approved-demo-once marker enables upload, 20 MB cap, 1 day retention; subsequent ordinary pushes do not upload. Existing artifact count before upload: zero. Private manual delivery remains unchanged.

User reviewed actual demo: narration improved, visuals not professional. Frame review confirms flat icon-like subjects, repetitive dark palette, excessive empty space and captions overlapping subject. Next visual acceptance requires real footage or high-quality rendered imagery and varied shot composition; technical export success is not artistic approval. Reduced vertical caption size and moved captions lower while preserving side margins.

Fixed caption regression expectation (48 margin, 11 font). Added opt-in Openverse photo search ahead of original illustration fallback, exact image host allowlist, no redirects, bounded downloads, CC-BY/CC0 only, attribution, minimum dimensions and relevance checks. Documentary CI exercises provider; actual photo availability pending. No new public artifact authorized by this change.

5fc0bb0 all CI passed, but actual documentary used five original illustrations. Added Openverse rejection diagnostics, moved local illustrations behind external providers, and added a professional preview gate requiring at least three photographic/footage scenes. This gate is a coverage proxy, not aesthetic certification. No new upload.

fbbfa17 preview passed with 3/5 photographic scenes; Openverse returned 504, empty results or disallowed hosts. Added opt-in 11-beat documentary script and enabled it in preview CI; gate now requires >=10 shots and >=60% photographic coverage. No public upload. Timing and visual review pending.

d444428 standard 73 passed, neural 5 passed, documentary failed with fallback editorial illustrations. Openverse now restricts search to Flickr/Wikimedia sources corresponding to existing download allowlist (API documented source filter); Commons candidate pool doubled to 16 and full-query CC-BY-4.0 fallback added. No host or license relaxation. Openverse metadata still requires independent license review before publication. New run pending.

3b0a99b standard 73 passed, neural 5 passed, documentary failed; all 11 Openverse searches empty. Added isolated CPU Blender studio renderer for three original product stills, with 12-minute storage-free CI, two threads and PNG validation. No integration or visual review claimed until smoke passes. No artifact upload.

Dec 14: d16932e standard CI green; Blender job cancelled by runner after package installation and 13 seconds of rendering, no Python exception or validated images. Pin studio runner to Ubuntu 24.04, reduce smoke source to 540x960 and 8 samples, retain 2 threads and 12 minute cap. Documentary now finishes and measures decode/audio before rejecting visual quality; removed artifact upload paths entirely per storage-free mandate. No local Kokoro package or model cache available. No deployment.

7ab5834: standard 73 passed, neural 5 passed; Blender failed explicitly Build without OpenImageDenoiser; documentary native export 40.868s but optional Remotion output validation failed. Disable unavailable denoiser, use native captioned export for required preview, preserve photographic gate and full decode/audio checks; add detailed optional finisher diagnostics and configuration regression tests. No delivery or deployment. New CI pending.

7e7468c: Blender 3 stills passed; neural 5 passed; standard cancelled; native 40.869s H264/AAC 4,471,911 bytes, -16.62 LUFS, -1.07 dBTP, decode passed, visual gate failed (4/11 photos and placeholders). Integrate original Blender stills in same ephemeral documentary job, distinguish original_3d from photos, require >=2 studio shots and 60% combined coverage, retain placeholder blocker. No artifact. New tests pending.

01d4ad0: neural 5 passed, studio passed, standard 2 failed (stale mocks and gate string), documentary 40.868s 4776754 bytes, 3 photos + 3 studio + 3 concept + 2 placeholders. Fixed test mocks to verify finished output and updated gate expectation. Added fourth studio angle for headset and distinct phone/skyline concept fallbacks. Retain coverage and placeholder gates; new CI pending. No private MP4 retrieved.

7cd5d35: standard CI 75 passed/1 failed (stale five-image assertion), studio passed, documentary 40.868s H264/AAC 5197047 bytes, 4 photos + 4 original 3D, rejected solely for placeholder illustration at microchip beat. Added distinct microchip, pedestrian and conversation fallback art; fixed count assertion and added storyboard fallback coverage test. Historical 68c30b3 standard and neural workflows both succeeded (49268885594/49268885624). No gate relaxation, no artifact upload or deployment. New CI pending.

2026-12-15: d5723ea CI 77 passed, 5 skipped; documentary 49397393568 passed all gates: 40.868s, 1080x1920, 6305498 bytes, 6 licensed photos + 4 original 3D + 1 original illustration, no placeholders, -16.62 LUFS, -0.88 dBTP. Historical 68c30b3 standard 51 passed and neural 2 passed. Added shared local demo acceptance and complete decode, regression tests and workflow triggers. Local runtime lacks Kokoro and model weights; no private MP4 transfer from public ephemeral runner allowed. No upload or deployment. New tests pending.

5b142a0: standard 80 passed/1 failed (finish mock missing Kokoro metadata and decode handling), neural 5 passed, documentary failed hybrid coverage. Historical 68c30b3 both workflows passed. Fixed mock, avoid duplicate audio analysis, add diagnostic counts and two original circuit-board studio compositions for engineering beats. Six renders expected; validation pending. No private MP4 retrieved or uploaded.

2026-12-15: 773764f CI 81 passed/5 skipped; neural 5 passed; Blender and documentary passed (40.868s, 6520255 bytes, 6 original 3D + 4 licensed photo + 1 original illustration). Added local --prepare-originals path and switched documentary CI to exercise it, temporary originals cleaned automatically and environment restored even on render failure. Local command: python -m creator_studio.demo NEW_OUTPUT --multi-shot --prepare-originals (requires Blender, FFmpeg, Kokoro dependencies and weights). No private binary retrieval from public CI; no uploads. New regression pending CI.

2026-12-15: b7e70a4 standard CI 82 passed/5 skipped, neural 5 passed, documentary passed with 4 photographs and 6 studio shots. Added opt-in deterministic original ambient score with temporary cleanup and existing ducking integration; regression tests added, pending CI. Local environment has no Kokoro or Blender and GitHub DNS unavailable; no MP4 delivered. No media upload or deployment.

2026-12-15: b388b00 associated standard, neural and documentary workflows previously reported green. 5d1252a adds local acceptance.json only after full decode and all gates, including SHA-256, byte count, duration and explicit editorial review requirement. No binary upload, delivery or deployment. Regression and CI validation pending; contents API blob guard used after checking main, not atomic branch lease.

2026-12-15: receipt implementation documentary 49460782963 and neural 49460782750 passed; standard 49460782814 cancelled, subsequent 49460792428 passed. Added offline checksum verifier ec3624a and four integrity tests 715f4c4. Receipt is not authenticated and does not prove editorial quality. New tests pending. No video retrieved, upload or deployment. Contents API writes, not atomic branch lease.

2026-12-15: e12a049 and 91494c4 standard CI each 90 passed, 5 skipped, 1 warning. 91494c4 introduces smoothstep pan/zoom easing (not actual Blender animation); 8ec9019 adds four small real FFmpeg frame regression cases. New CI pending. Documentary workflow not triggered by quality.py change; workflow path discovery attempted but guessed paths returned 404. No new video, upload or deployment.

2026-12-15: 5f0c8ff standard CI 94 passed, 5 skipped, 1 warning (10.39s). Located licensed-preview.yml via historical commit. 4a582b3 expands render triggers to creator_studio/*.py and neural requirements, enables original score and verifies local receipt. Existing 25-minute timeout and cleanup retained; no artifact uploads. Full render pending; no MP4 retrieved or deployment. File-level SHA guarded writes, not atomic branch lease.

2026-12-15: af2aeea standard CI 94 passed/5 skipped; offline studio and documentary passed (40.869s, 6178595 bytes, Kokoro, 6 original 3D and 3 photos, -16.59 LUFS). Optional animation not exercised. df9f58e adds explicit 24-frame Blender animation smoke with frame hash diversity and FFmpeg decode, within existing timeout and cleanup. Pending CI; animation not yet integrated, no private MP4 delivery. File SHA guarded writes, no atomic branch lease.

2026-12-15: e92c542 standard CI #73 success; documentary #29 in progress at check. Next optimization: invoke Blender once with conditional --animate rather than twice, and move frame count/hash/decode validation into asset preparation so CI need not repeat animation. Avoid cancelling active documentary. Private delivery remains unresolved.

2026-12-15: Added metadata-only editorial diagnostics for missing/mismatched subject evidence and repeated asset identities, with technology/science/travel negative fixtures. Diagnostic only; no pixel semantic certification or new media delivery. CI pending. Previous documentary 49510776542 passed technical gates with 1/11 photos, 6 original 3D, 40.869s.

2026-12-15: a7bfcfd standard 106 passed/5 skipped, neural 5 passed, documentary 49530081234 passed (40.869s, 6446239 bytes, 1 photo and 6 original 3D). Preserve provider titles and curated subject/tags through selection for editorial diagnostics; extend three-topic provider tests. No semantic pixel verification, new artifact or deployment. New CI pending.

2026-12-15: d0b2f1b CI 106 passed/5 skipped, documentary 49531712448 passed (40.869s, 6569390 bytes, 1 photo/6 original 3D). Added opt-in local CLIP image gate via CREATOR_SEMANTIC_MODEL, local files only, cosine threshold 0.24 provisional, rejects failed image candidates, records accepted evidence. Offline mocked policy tests only; real model calibration and video verification pending. No deployment or artifact.

2026-12-15: 0d562cd CI 113 passed/5 skipped; neural 5 passed; documentary 49533279731 passed (40.869s, 6574150 bytes). Added manually dispatched 15-minute CPU semantic smoke with immutable model revision, safetensors-only weights, original geometric pixel fixtures and cleanup. Not yet dispatched; geometric ranking is not cross-topic calibration. No artifact or deployment.

2026-12-15: 9a4edec CI 113 passed/5 skipped; semantic workflow push 49535441718 failed before jobs, exact annotation unavailable. Add narrowly scoped push trigger, move runner temp expression to step env, resolve and log immutable model revision for push (manual dispatch still requires explicit revision). No routine model downloads, artifact or deployment. Validation pending.

2026-12-15: 9b54e53 standard CI 113 passed/5 skipped; semantic 49536688381 started but official B/32 snapshot lacked allowed weights. Add bounded candidate checkpoint discovery, explicit safetensors preflight and loader enforcement; trigger on smoke script edits. Candidate compatibility not yet verified. No artifact/deployment.

2026-12-15: 9b4a658 standard 113 passed/5 skipped; semantic 49538477874 real pixel ranking passed with LAION revision 1a25a446712ba5ee05982a381eed697ef9b435cf; documentary 49538478831 passed (40.869s, 6872937 bytes, 2 photos/6 original 3D). Enable pinned model in bounded documentary workflow, require accepted evidence for licensed photos, print scores, cleanup and avoid cancellation of active builds. Video frames and original illustrations not certified; threshold provisional. No artifact delivery; validation pending.

2026-12-15: c093a76 CI 113 passed/5 skipped; semantic documentary 49541579919 active, not cancelled. Add reusable editorial caption preset with translucent dark backing, larger regular-weight type, preserved safe margins and legacy outline option; FFmpeg portrait/landscape decode fixture. Visual approval pending; no artifact or deployment.

2026-12-15: 28a90cb CI 114 passed/5 skipped; documentary runs 49541870737 and 49541579919 failed unresolved visual blockers with Kokoro present. Photo gate was applied to authored original illustrations too, causing fallback placeholders. Scope photo gate to non-original or external provider assets; original assets retain existing manifest selection and are not pixel-certified. Add regression and rejection evidence logging. Acceptance unchanged. Dependency warning remains; no delivery.

2026-12-15: b561b6c CI 115 passed/5 skipped, neural 5 passed, documentary 49544457684 failed hybrid coverage (6 studio, 0 photos/footage, 11 shots); photo score 0.2187 rejected at 0.24. Add two bounded full-subject search variants for semantic-enabled local licensed discovery, retain original query as acceptance target, three-topic regression. No threshold or coverage relaxation; candidate availability and dependency conflict remain pending. No artifact.

2026-12-15: a08157d CI 118 passed/5 skipped, neural 5 passed, semantic documentary 49546152089 passed with 1 photo and 6 original 3D of 11. Add bounded native animation profiles (draft 540x960/12fps, editorial 720x1280/18fps default), preserve two-second duration, frame uniqueness checks and 30fps output. Runtime and editorial review pending; existing Blender fixture remains subject-specific. No artifact or deployment.

2026-12-15: 224c054 animation builds active; previous semantic documentary verified 40.869s, 6331092 bytes, accepted photo cosine 0.29244. Extract generic normalized camera keyframe application and separate electronics fixture direction, with mock regression across different targets. Geometry remains fixture-specific; no new artifact. Existing active builds preserved.

2026-12-15: 618e3a4 CI 123 passed/5 skipped and studio smoke passed; documentary active. 224c054 documentary passed 40.869s, 6883974 bytes, H264/AAC, Kokoro log, 1 photo/6 studio of 11. Add independent narration-context CLIP gate (provisional 0.20) alongside unchanged subject 0.24; reject keyword-only matches with mocked negative tests across three topics. Real-image calibration and editorial review pending; no artifact uploaded or deployment. Existing active runs preserved.

2026-12-15: cb3eed8 CI 127 passed/5 skipped, neural 5 passed, documentary 49551228761 passed 40.869s/6908967 bytes with subject .29244 and context .22187. Repeat 49556436020 failed 6 studio/0 licensed of 11; providers returned zero eligible assets. Add independent original 3D modern phone fixture composition for mobile phone beat, preserve board animation visibility and existing gates, extend actual Blender smoke to seven renders. This is fixture asset coverage, not generic geometry library completion. No artifact; delivery allowance still unverified.

2026-12-15: 0c1767b studio smoke 49558944840 passed seven stills, CI 49558944801 127 passed/5 skipped, documentary 49558944695 passed 40.869s/6740677 bytes, 7 original 3D/11 without external photography, -16.6 LUFS/-0.91 dBTP. Manual delivery run 49561976837 active; do not cancel. Add optional declared composition diversity/coverage and adjacent repeat diagnostics with three-topic fixtures; engine composition metadata population still pending, not pixel certification. No upload initiated by this change.

2026-12-15: User rejected delivered video editorially. Switch generic candidate order to external footage, Pexels photos, existing licensed photos, then studio and local fallback. Add bounded Pexels photo adapter and midpoint semantic gate for external clips when verifier enabled. Three-topic mocked photo discovery tests. Free Pexels key not configured/verified; live provider and full editorial validation pending. No artifact upload or deployment.

2026-12-15: b92161b CI 138 passed/5 skipped, neural 5 passed, documentary 49569804429 passed 40.869s/6715616 bytes but 0 internet assets/7 studio. Replace midpoint-only clip check with three samples of the actual edited interval, require subject and context for all samples, reset evidence between candidates. Three unrelated mocked negative fixtures. Live credentials and editorial review remain blocked; no upload or deployment.

2026-12-15: af59498 CI 141 passed/5 skipped, neural 5 passed, documentary successful. Require explicit Pexels video creator/source/license provenance and route provider clips to network downloader rather than local-file branch; three-topic mocked tests. Pixabay API requires 24-hour caching and prohibits systematic downloads (https://pixabay.com/api/docs/); defer live integration under no persistent cache constraint. No delivery allowance verified, no upload.

2026-12-15: 04c886f latest CI/neural/documentary passed; documentary 49603913664 40.869s/6911955 bytes, 1 licensed photo/6 studio of 11. Wire optional repository PEXELS_API_KEY secret only into render step; add opt-in manual internet_first acceptance requiring majority verified real-world media, without mandatory studio shots in that mode. Require semantic evidence for external footage as well as photos. Existing technical mode retained. No credential created, live Pexels unverified, no upload or deployment. Editorial approval still required.

2026-12-15: Pexels not issuing keys per user. Add keyless Wikimedia video discovery ahead of still photos, reuse strict CC-BY/CC0 attribution and restrictions policy, original video URLs only, 80 MiB limit, HTTPS allowlist, no redirects, existing multi-frame semantic gate. Three-topic mocked tests; live retrieval and render pending. No upload or deployment.

2026-12-15: bf8a79f CI and documentary successful, neural active preserved. Add opt-in CREATOR_ARCHIVE=1 keyless Internet Archive movie discovery with explicit CC-BY/CC0 creator provenance, bounded metadata and MP4 size, strict no-redirect download policy, three-topic mocked tests and existing semantic gate. Archive CDN redirects may prevent live downloads; do not claim live support until validated. No upload or deployment.

2026-12-16: Stalled-run recovery milestone. Rechecked d140bf4 and actual documentary job 152783902172 (run 49612092985): 40.869 s, 6,912,475 bytes, six original 3D shots and one semantically accepted photo, composition coverage 0.0. The last scheduled run ended in 16 s with no implementation. Batched changes: bounded word-order-independent Archive search and same-asset CDN redirects with exact HTTPS host/path validation, enabled Archive in bounded documentary CI, capability-based lazy provider plan with narration-enriched secondary discovery, original curated asset full-subject matching, output-aspect semantic crops and rejection of too-short external clips, per-shot license/provider/source and honest authored composition metadata, adjacent composition preference within a provider, stable fallback palette without fixed branding, topic-neutral offline planner and source URL propagation. Added portable offline regression suite for technology/science/travel, redirects and fail-safe provider order; 10 unittest cases passed locally (including parameterized negative cases), compileall and workflow YAML checks passed. Full pytest and real Kokoro unavailable in local environment; CI validates the batch. Archive live acquisition and cropped semantic scores remain unverified. Manual artifact delivery now requires explicit free-storage verification and majority real-world acceptance; no allowance verified, no upload. No Railway deployment or publishing. Editorial approval remains mandatory.


2026-12-16: Rechecked main 390c4db and actual CI 49717494069 (166 passed, 5 skipped, 20 subtests); preceding documentary 49717482226 passed 40.869s/6,954,974 bytes, one verified licensed photo and six original studio shots of 11, -16.59 LUFS. Neural smoke 49707238938 passed 5 tests. Editorial bottleneck remains external media coverage, not technical export. Implemented opt-in authored comparison/sequence motion graphics in generic renderer, REST and MCP: bounded distinct labels must occur in narration order, native-size landscape/portrait plates with caption safe area, narration-offset timed reveals, original-media provenance and explicit unverified claim/timing metadata. Authored graphic overrides stock search; existing stock policy and compact limits unchanged. Four local regression tests passed, including three unrelated topics and an actual FFmpeg render and frame comparison with synthetic test audio. Full suite and neural production render pending CI; no artifact upload, Railway or publication. Graphic labels are supplied by the caller, not independently verified facts or automatically generated storyboard content. Next: incorporate verified source-guided graphic direction and improve actual licensed-media coverage; user editorial approval still required.
