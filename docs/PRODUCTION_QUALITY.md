# Production quality path

The compact Railway preview remains 360p, offline eSpeak, one render attempt/day and 20/month. Do not enable Kokoro or Full HD on its 500 MB runtime without a benchmark and explicit resource review.

## Drafting
POST /storyboard and MCP draft_storyboard provide a deterministic editable draft and review metadata, with optional user-reviewed facts. This is not AI research. ChatGPT can supply original researched scripts via the existing create_video tool once authenticated remote MCP connectivity is established.

## Production rendering
The existing CLI accepts --resolution 1080 for 1080x1920 vertical output and supports optional local Kokoro. Test these in ephemeral standard GitHub runners with no artifact uploads, no paid APIs and no permanent storage. A finished private video still requires an approved secure delivery path; do not commit media or credentials to the public repository. Natural voice model licensing, actual model inference, media provenance, cinematic footage and end-to-end MCP OAuth are separate validation tasks. Do not claim these are operational before testing.

## 2026-12-13 — Full HD smoke coverage
Added a real two-scene 1080x1920 offline render test to the existing pytest suite. It checks codecs, pixel format, frame rate, caption text and decoded motion frames. Output stays in pytest temporary storage; no uploads. CI verification pending at commit time. Railway retry remains failed and previous compact deployment is sleeping; no new deployment attempted. Neural voice and secure delivery remain separate work.

## 2026-12-14 — Neural pipeline reuse
Prior Full HD CI run 49141260977 passed (39 tests, one warning). Reuse a CPU Kokoro pipeline per render job and reject empty, non-finite, non-mono or silent output. Added model-free regression tests; actual neural inference remains unverified. Compact Railway restrictions unchanged. No deployment attempted; billing entitlement remains unverified.

## 2026-12-14 — Source attribution
CI 49166645566 passed 44 tests. Draft REST and MCP interfaces now accept optional source_urls aligned with supplied facts; metadata records zero-based scene index, claim, URL and unverified status. URLs are not fetched and no research verification is implied. Regression tests added; new CI pending. Dashboard editing and persistence of provenance through final rendering remain future work. Railway retry failed; no deployment attempted, billing entitlement unverified.

## 2026-12-14 — Dashboard provenance
Scene source URL inputs show unverified status and clear on narration edits. Render API and repeated validation retain optional HTTP(S) attribution; final result records unverified claims. Added validation regression coverage. CI pending; local checkout unavailable due to DNS. No deployment attempted.

## 2026-12-14 — Real neural inference gate
Dashboard CI 49239353277 succeeded. Added opt-in two-utterance real CPU Kokoro smoke test and path-filtered standard runner workflow with ephemeral model downloads, no artifacts or persistent cache. Actual inference result pending. No Railway changes.

## Neural workflow configuration correction
Run 49239883613 failed immediately with no jobs. Move runner.temp from job-level env to inference step env, where runner context is supported. Actual inference remains pending. No deployment or persistent storage changes.

## Neural Full HD integration gate
Real CPU inference run 49259001270 and regression run 49259001174 passed. Added opt-in two-scene 1080x1920 Kokoro render test with decoded AAC signal, H264 dimensions, captions and provenance checks. Output remains ephemeral; integration result pending. No Railway changes.

## Neural video caption assertion correction
Run 49259356405 produced a 6.1-second Full HD neural video; test failed on expected caption line wrapping, before decoded audio assertions. Normalize whitespace in assertion while retaining exact words and all codec/audio checks. Regression run 49259356404 passed. No deployment.

## Editorial quality gate
Neural integration run 49268885624 passed. Record actual narration engine and per-scene visual source; explicitly flag preview voice and placeholder illustrations and mark every export unreviewed. This is metadata, not a subjective quality score or cinematic upgrade. CI pending.

## Integration decision and first stock upgrade
Reviewed Automated Video Generator README: Node/Remotion, optional Voicebox and keyless Openverse, Pexels recommended. Retain existing Python API and Kokoro; evaluate isolated Remotion worker rather than wholesale migration. Existing Pexels adapter now ranks unused clips by narration coverage, tries alternate downloads and avoids repeated source footage. Added selection regression tests. No new dependency, credentials or deployment. CI pending; keyless media and Remotion not integrated yet.

## Keyless curated media adapter
Local-only CREATOR_LOCAL_MEDIA directory with manifest.json array of file, license (CC0, CC-BY-4.0, original), source, photographer, tags and optional duration. Matches query tags, rejects escaping paths and unknown licenses, preserves credits. Operator must verify license claims. Disabled in cloud mode. This enables real footage without keys; Openverse discovery/download and Remotion remain pending. CI pending.

## Openverse discovery adapter
Both CI runs for 5b0d796 passed (49271099417, 49271099375). Added standalone keyless Openverse image search with conservative CC0/CC-BY-4.0 filtering and unverified attribution metadata. Mock regression test; no asset download, render integration or live API validation yet. Avoid arbitrary remote asset downloads until SSRF and license review controls exist.

## Documentary-length neural render gate
Openverse standard CI 49271572199 passed. Added a five-scene 30–60 second vertical 1080p documentary smoke test using af_heart and actual Kokoro. Explicitly retains placeholder visual blocker; not a finished cinematic demo. Ephemeral runner output only; private delivery unresolved. CI pending.

## Licensed photographic compositions
Documentary neural CI 49285309042 and standard CI 49285309041 passed. Local curated media now supports JPEG/PNG in addition to MP4; bounded image decoding, RGB conversion, animated crop, distinct visual-source metadata and preserved credits. Added discovery regression test. No live asset acquisition or subjective quality validation yet. CI pending.

## Actual curated image rendering regression
Standard CI 49286732064 and neural CI 49286732049 passed for d40025a. Added real Kokoro/1080p regression using two distinct original synthetic image fixtures, verifying the actual image rendering path and credits instead of discovery alone. Fixtures are not cinematic photographs. CI pending; private demo delivery remains unresolved.

## Opt-in Wikimedia photo acquisition
Added local-only CREATOR_COMMONS=1 fallback with fixed Commons API and upload host, no redirects, bounded image downloads, CC0/CC-BY-4.0 metadata filtering and attribution. Metadata is not independent license clearance. Mock tests added; live retrieval and CI pending. Production unchanged.

## Local music mixing
Opt-in CREATOR_LOCAL_MUSIC directory with music.json (file, license, source, photographer). Local-only bounded file, explicit attribution, looping bed, fades, speech sidechain ducking and loudness normalization. FFmpeg execution regression test added; CI pending. No music asset bundled or acquired. No cloud change.

## Measured neural caption chunks and local demo entrypoint
Music CI 49288386258 and 49288386188 passed. Kokoro synthesis returns measured chunk durations; captions use these when text matches exactly, fall back to scene proportions otherwise, and report measured scene count. No word-level alignment claim. `python -m creator_studio.demo NEW_OUTPUT_DIR` attempts five-scene actual Kokoro 1080p local media render, rejects placeholder/duration failures as preview only, never uploads. Requires local Kokoro/FFmpeg and licensed sources; CI and live demo pending. Chat runtime lacks Kokoro and DNS to package/model hosts. Remotion remains pending.

## Optional Remotion finishing worker
Prior caption/demo CI 49295277948 and 49295278049 passed. Added isolated local Node/Remotion 4.0.549 finishing worker for animated title overlay on existing narrated/captioned export, preserves original, validates duration/codec/resolution, no external media fetches. Free-license eligibility required; no cloud execution or paid purchase. Separate standard public-runner smoke workflow uses original three-second synthetic fixture, no artifacts or persistent caches. Direct deps pinned, transitive lock pending. Actual Remotion smoke and demo delivery pending. No claim of multi-scene transitions yet.
