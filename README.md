# Creator Studio AI

Local-first faceless video production and MCP orchestration. No paid generation API is required.

## Quick start

See [setup instructions](docs/GETTING_STARTED.md). Render the [smartphone example](examples/smartphone.json) using the CLI, or use the local web dashboard or MCP server.

This is a single-user MVP, not a hosted ChatGPT app. Do not expose it publicly without authentication. Publishing is deliberately not implemented.

## Phase 2 (v0.2.0)

See [quality and integration notes](docs/PHASE_2.md). Local `/health`, animated cards, caption styling, normalized narration, media validation and expanded tests.

## Phase 3 (v0.3.0)

[Protected cloud deployment guide](docs/PHASE_3.md). Single-process REST/MCP, HTTPS reverse proxy, owner authentication, optional external OAuth verification, persistent quota and output storage, bounded workers and backup scripts. No cloud resources have been provisioned.

## Phase 4: editorial quality and storage-free CI

[Phase 4 notes](docs/PHASE_4.md): automatic standard-runner tests without artifact uploads, varied scene motion, punctuation-aware caption layout, and hosting decision notes. No cloud deployment or publishing.

## Editorial prototype

The new mobile storyboard editor includes a four-scene Beyond Tomorrow example, configurable original vector-like illustrations, render status and MP4/SRT downloads. The preview remains an offline prototype, not a photorealistic stock-footage video. The existing compact quota is unchanged.

The offline storyboard draft endpoint and MCP tool create editable four-scene drafts and metadata, not independently researched facts. See [production quality roadmap](docs/PRODUCTION_QUALITY.md).
