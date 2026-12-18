# Local clip workspace v1

This works with any validated [Scene Plan v1](SCENE_PLAN.md). The clip engine retains independent preview versions, an explicit approval record, and immutable content hashes. It is not a hosted service, a semantic quality judge, or an automatic approval system.

## Workflow

Use a separate workspace per project. Each command accepts a local path; the workspace is not exposed via the hosted API or MCP server.

```sh
python -m creator_studio.clips render --plan plan.json --workspace work --scene-id prepare
python -m creator_studio.clips status --plan plan.json --workspace work
```

Review the generated `work/clips/prepare/VERSION/final.mp4`. The command prints the version ID and media/evidence metadata. If the clip is suitable, explicitly approve it:

```sh
python -m creator_studio.clips approve --workspace work --scene-id prepare --version VERSION
```

Repeat for other scenes. Create a local JSON file containing a map of each scene ID to its chosen approved version ID, then:

```sh
python -m creator_studio.clips assemble --plan plan.json --workspace work --versions selected.json
```

The assembly is in `work/exports/EXPORT_ID/final.mp4`, with shifted captions and a manifest listing the versions and their source evidence. The engine performs an actual decode check. Stream-copy assembly avoids re-encoding the approved clip video streams. It rejects missing approvals, mismatches, altered files, stale inputs and missing-media fallbacks. An approval acknowledges operator review, not independently proven semantic accuracy.

A changed scene is rendered again with the same ID. Its previous approved version remains intact, and other unchanged scenes do not need rerendering. A changed project title, format, voice, narration engine or render resolution invalidates affected clip versions. Reordering scenes does not change their fingerprints. The status command identifies current/stale versions. To preserve consistent resolution, select the same `--resolution` (360, 720 or 1080) for render, status and assembly.

## Boundaries

- Offline and local CPU operation by default. Stock remains opt-in through the existing validated plan and provider system; fallback cannot be approved.
- Six versions per scene, thirty scene IDs per workspace, six exports, existing storage admission checks. Archive a workspace manually when necessary. No automatic deletion of approved versions. The limit is an admission guard, not an exact disk quota.
- Retains final clip previews, captions, result metadata and approvals; transient media are removed. No artifact uploads, cloud changes or publication.
- Single local writer, trusted local filesystem, no multi-user locks or server API.
- Clips use the existing single-scene rendering context. They do not yet coordinate stock deduplication or transitions between adjacent scenes. No global soundtrack: per-clip background music is rejected to prevent restarting a track between clips.
- Requires a human/operator to evaluate actual visuals and narration; this is version/review infrastructure, not a professional-quality guarantee.
