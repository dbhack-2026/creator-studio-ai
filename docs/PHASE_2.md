# Phase 2 — integration and quality hardening

Version 0.2.0 adds gentle zoom on original cards, caption safe-area styling, upward rounding of speech duration, one-pass audio loudness normalization targeting -16 LUFS, and mandatory ffprobe checks of the output codec, dimensions and duration. It also exposes /health and handles missing assets and worker failures more explicitly.

## Test matrix

- Unit tests: duration rounding, visual/caption settings, stock URL guard, no-key behavior.
- Real render: offline eSpeak + FFmpeg, H.264/AAC, caption export.
- Job tests: invalid ID, interrupted state, success and failure.
- REST tests: health, invalid payload and missing artifacts.
- MCP tests: SDK tool registration and invocation delegation (not a remote transport test).

Run `python -m pytest -q` with the installed dependencies. GitHub Actions is manual to conserve the owner's quota. Run the workflow from the Actions tab only when desired.

The development runtime cannot clone GitHub or install the MCP/Kokoro packages. A separate local smoke harness exercises the same revised media commands; it is not a full test of this repository checkout. Live stock searches, Kokoro, hosted MCP authentication and remote transport are still unverified.

The no-key pilot remains an animated-card explainer, not photorealistic footage. Captions are estimated at phrase level, not speech-aligned. Free hosting and ChatGPT app registration are Phase 3/4, not yet deployed. No publishing, paid API, or automatic workflow execution is enabled.
