# Run Creator Studio AI

## Linux / WSL / macOS

Use Python 3.11 or 3.12. On Debian/Ubuntu install system dependencies:

    sudo apt-get update
    sudo apt-get install -y ffmpeg espeak-ng fonts-dejavu-core libsndfile1
    python -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt

FFmpeg must have libx264 and libass/subtitles support. On macOS install ffmpeg and espeak via Homebrew; configure CREATOR_FONT if needed.

### Render the first pilot without keys

    python -m creator_studio.cli examples/smartphone.json --output output/pilot --resolution 1080

The output includes final.mp4, captions.srt, result.json, narration WAVs and intermediate segments. The no-key version uses original procedural title cards; it is not a fully AI-generated cinematic video.

### Optional higher-quality voice

    pip install -r requirements-kokoro.txt

Set "tts": "kokoro" in your project JSON. Kokoro runs locally on CPU after model/voice downloads. Choose bm_george, bf_emma, af_heart or am_michael. eSpeak is an intelligible but robotic fallback, not equivalent quality. The first model download requires internet. Review model and voice licenses before commercial use.

### Optional free stock

Obtain a Pexels API key at https://www.pexels.com/api/ and export PEXELS_API_KEY in your shell (never commit it). Set "stock": true. Each scene's query drives a stock search; if unavailable the render falls back to a card. result.json includes credits and source URLs. Verify licensing and attribution before publication. Search results are not guaranteed to depict exact products.

### Local dashboard

    python -m uvicorn creator_studio.api:app --host 127.0.0.1 --port 8000

Open http://127.0.0.1:8000. API docs: /docs. Run only one worker. Jobs persist on disk under CREATOR_DATA (default data); interrupted jobs are marked on the next status request. Submit again to retry. The dashboard accepts JSON storyboards and shows a preview. Do not expose this unauthenticated service to the internet.

### MCP

    python -m creator_studio.mcp_server

For a local MCP client use the command with an absolute path to the virtualenv Python and set cwd to the repository. To test Streamable HTTP locally:

    python -m creator_studio.mcp_server --transport streamable-http

Endpoint: http://127.0.0.1:8765/mcp. Tools: create_video, get_job_status, find_stock_footage, review_video. The MCP and web servers should NOT run against the same data directory concurrently: use one job-owning process at a time. To see a render from MCP, open the files under CREATOR_DATA locally. The preview_path is a relative route, not a publicly accessible link. A hosted ChatGPT app requires HTTPS, proper OAuth/access control, and applicable account support; do not tunnel this unauthenticated server as-is.

### Tests

    python -m pytest -q

The integration test renders a small real MP4 with eSpeak and FFmpeg. Optional Kokoro, Pexels and MCP transport require separate environment smoke tests.

## Scope and next milestones

This is a single-user MVP, not a public SaaS. Scripts and scene headings are supplied by the caller (e.g. ChatGPT); no LLM API is invoked. Captions have approximate phrase timing based on measured scene audio, not word-level alignment. No background music, transitions beyond cuts, AI video generation, thumbnails, YouTube research, OAuth, upload or publishing are implemented yet. No hosting has been provisioned. Add verified authorization and durable worker scheduling before deploying publicly. CPU, storage and optional third-party quotas are still real costs.

Pexels: https://www.pexels.com/api/
Kokoro: https://github.com/hexgrad/kokoro
MCP SDK: https://github.com/modelcontextprotocol/python-sdk
FFmpeg: https://ffmpeg.org/

## Phase 2 improvements

See [PHASE_2.md](PHASE_2.md). The renderer animates title cards, normalizes audio, and validates final resolution and codecs. `/health` reports local binary readiness. Captions still use estimated phrase timing.
