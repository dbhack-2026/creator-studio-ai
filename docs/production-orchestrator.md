# ChatGPT-first production orchestration, v1

Use the existing local clip and frame-locked production engine instead of
reimplementing research, creative generation, or editing inside the renderer.
The orchestrator is a persisted, bounded request/response workflow. It never
invokes a remote model, obtains API keys, changes cloud resources, or publishes.

## Local workflow (private stdio MCP)

Set dedicated `CREATOR_ORCHESTRATOR_ROOT`, `CREATOR_VISUAL_ROOT`, and, when
using recorded narration, `CREATOR_NARRATION_ROOT`. Existing local Kokoro
configuration is required if a scene lacks a narration asset. Run the existing
MCP server using private stdio; the new functions are local-only, not new public
HTTP endpoints. Remote authenticated integration and deployment are separate.

1. `start_production(topic, format, resolution)` -> project ID and creative request.
2. ChatGPT researches facts and independently prepares a directed sequence.
   `submit_production_direction(project_id, direction)` -> per-scene asset briefs.
3. Generate/stage original images and reviewed motion contracts, optionally
   via `prepare_semantic_scene`; bind narration and sound using existing contracts.
   `bind_production_assets(project_id, bindings)` compiles the complete scene plan.
4. `render_production_clip(project_id, scene_id)` creates/reuses the exact-input
   clip. Blocking engine findings prevent external review acceptance.
5. `request_production_review(project_id, scene_id)` returns a bounded
   full-duration downscaled MP4 with actual synchronized audio, source/proxy
   digests, narration, and required rubric dimensions. The vision/audio client
   must materialize and inspect the proxy (base64 transport is not a model
   invocation). Inspect the original at native resolution if fine edges are
   uncertain. The proxy is temporary and is not uploaded by the service.
6. `submit_production_review(project_id, report, scene_id)` requires project_id, scene_id (null for film), origin
   (chatgpt_director/operator_reviewed), video_sha256, proxy_sha256, checks
   (relevance, purposeful_motion, edges, captions, narration, rights, each
   pass/fail/unknown), and notes. Any fail/unknown leaves the clip unlocked.
   Checks are reviewer attestations, not independent semantic certification.
7. `revise_production_clip(project_id, scene_id, binding)` replaces only the
   rejected scene's binding and rejects identical/already-rendered input. Other
   clip identities/approvals remain untouched. Existing narration/script is
   preserved; broader storyboard edits currently require a new project.
8. Once all clips are locked, `assemble_production(project_id)` creates a
   frame-locked, technically checked **draft**. Invalid/unknown caption timing or failing audio mastering blocks film review. A second review request without a
   scene ID covers the complete film and adds continuity to the rubric.
9. A failed film review can explicitly target a clip for revision; accepted
   peers remain locked. All-pass film review marks ready_for_user_review, not
   published, not automatic human approval. `get_production_status` resumes the
   workflow and returns export metadata.

Limits: eight local projects, existing six clip-version/export limits,
private path/ID validation, project-level nonblocking lock, atomic state writes,
storage admission, no generated code execution, no user-supplied output paths.
The review proxy is capped at 6 MiB raw; transport uses base64. Render recovery
reuses a completed exact-input clip after an interruption. Failed attempts count
against the per-scene attempt budget. Assembly uses existing bounded draft
exports; interrupted assembly may consume an export slot.

The current implementation cannot automatically initiate a ChatGPT session from
a hosted server or automatically interpret a base64 video; a capable authorized
client is required. The direction duration is an estimate; actual narration
determines timing. The regression test renders real H.264/AAC clips with
synthetic test speech and simulated review decisions; it verifies control flow,
not professional quality or editorial correctness.

## External narration and local review files

Use `stage_narration_audio(wav_base64, narration, origin, chunks)` over private
stdio MCP, or `creator_studio.narration_asset.stage` locally. Convert a reviewed
speech take to mono PCM16 WAV at 16–48 kHz and .65–30 seconds per scene. It is
validated, hash-addressed, deduplicated and admitted under a 128 MiB local asset
cap. Optional sample chunks must exactly cover the stated text and decoded audio.
The origin (chatgpt_generated, operator_supplied, operator_recorded) is attested,
not ASR-verified. Old narration references remain compatible.

For a local vision/audio client, run
`python -m creator_studio.director_client PROJECT_ID NEW_DIRECTORY --scene-id ID`
(omit scene ID for full film). This writes the actual synchronized review MP4
and its scoped JSON packet, verifies the proxy SHA-256, and refuses overwrite.
The client must review the media separately; no hidden AI call is made.

When review is unknown or rejected but the existing technical checks pass,
`assemble_production_diagnostic` may create a **private diagnostic** for
evaluation of the complete sequence. It reuses the existing checked preview
assembler, records exact clip versions, and never locks clips, changes the
production stage or authorizes publishing. Repeated calls with the same
versions return the verified existing diagnostic; targeted revisions stale it.
Normal film assembly still requires every clip to be explicitly locked.
