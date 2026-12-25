# Editorial jobs: the first new-topic integration pilot

The existing local API `POST /jobs/scene-plan` and MCP `create_video_from_plan`
accept any validated Scene Plan v1 with `production_profile: editorial_v1`.
They now execute the same clip-level producer as the local script-to-preview
pipeline at Full HD. MCP also exposes `create_editorial_video` for arbitrary
reviewed English scripts. Cloud restrictions and legacy rendering are
unchanged. The job result links selected clip evidence; "completed" means
a preview exists, not that the video is professionally approved.

Local operator invocation (requires FFmpeg, Kokoro and optional semantic model):
```sh
python -m creator_studio.production_job --plan examples/infrastructure-pilot.json --workspace /tmp/editorial-pilot
```

The example is an input, not a hardcoded production recipe. Technical gate:
native 1080x1920 H.264/AAC, seven actual selected clips, faithful captions,
neural narration, decode, audio, and review receipt. A human still needs to
watch the result, including whether the fallback visuals communicate the story.
The build expects 30–75 seconds; 45–60 seconds is the editorial target.
No music is added, no publication, and CI defaults to no retained artifacts.

## Pilot factual source notes
- Water delivery through pipes, pumps, storage: EPA, https://www.epa.gov/dwreginfo/drinking-water-distribution-system-tools-and-resources
- Distinct sewer-connected wastewater collection and treatment: EPA, https://www.epa.gov/system/files/documents/2026-02/sdwa.pdf (drinking water cycle, p. 18)
- Age, deterioration and maintenance: EPA, https://www.epa.gov/dwsixyearreview/drinking-water-distribution-systems

The script is original paraphrase, not a claim about the underground layout of
any particular city. Stock is explicitly enabled for this example only.
