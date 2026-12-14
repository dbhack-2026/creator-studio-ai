# Optional local Remotion finishing worker
Uses the existing Python final.mp4 (including narration, music and captions) as a local source, and adds an animated documentary title. No remote media, no deployment, no publishing. The original FFmpeg export is preserved. This is a first finishing pass, not a multi-scene transition engine.
For individuals or teams qualifying for Remotion's free license only: https://www.remotion.dev/docs/license/faq
Node 22, ffprobe and npm required. From this directory:
```sh
npm install --no-audit --no-fund
CREATOR_REMOTION_FREE_LICENSE=1 node render.mjs /absolute/path/final.mp4 /absolute/path/finished.mp4 "Documentary title"
```
Pinned direct dependencies; transitive dependencies not yet locked. No cloud use. Output is local, not automatically delivered. No automatic license purchase. Do not use if ineligible for the free license.
