# Compact hosting candidate (no provisioning)

A small, offline-rendering profile for a single-owner pilot. It is not a promise that any particular free service can run FFmpeg within its RAM limit.

Set environment variables before startup:

    CREATOR_CLOUD=1
    CREATOR_PROFILE=compact
    CREATOR_DATA=/path/to/dedicated/persistent-volume
    CREATOR_ORIGIN=https://your-actual-host
    CREATOR_OWNER_PASSWORD=<random secret, at least 32 ASCII characters>
    CREATOR_MCP_TOKEN=<different random secret, at least 32 ASCII characters>

Use the existing protected ASGI application (creator_studio.cloud:app), one process and one instance, served behind the hosting platform's HTTPS proxy. Never use the unprotected local API directly on a public network. Do not commit actual credentials. Disable Kokoro and Pexels. Attach a persistent volume before serving requests; SQLite quota and output state must survive restarts. Check file permissions and available disk on the deployed account. This is not suitable for a request-throttled Cloud Run instance: it uses a background worker and must have CPU available for the entire render. An interrupted render is marked interrupted when next queried; it is not retried automatically.

Compact restrictions, enforced in code:
- 360p, 4 scenes, 70 words, 45 seconds maximum planned narration/video length (encoder padding may add a small amount).
- Local eSpeak and original generated cards only.
- One render active/queued, 180-second worker timeout, one attempt per UTC day and twenty per UTC month. SQLite counters are transactional. No automatic retry.
- 300 MiB application data admission threshold, 64 MiB minimum free disk. This is an admission guard, not a hard file-system quota; reserve space for intermediate files and archive media offline. No automatic deletion of user videos.
- Single-threaded encoders and one filter thread.

Railway's current no-card Free plan offers one project, 0.5 GB RAM and up to 1 vCPU per service, a 0.5 GB volume and monthly credit with enforced service stop when exhausted. Review the actual account's plan/entitlement and do not upgrade. Source: https://docs.railway.com/pricing/free-plan . A real 512 MB deployment benchmark, durable volume verification, authentication/HTTPS tests and platform sleep/restart behavior remain required. No account has been linked, no service deployed. External ChatGPT OAuth is still unconfigured; bearer-token access alone does not establish ChatGPT app compatibility.

Google Starter Tier is a managed AI Studio deployment path with restricted IAM; no general Python container/job deployment assumed. Do not run the previous Google Cloud billing-enabled script for that tier.

The default existing local and VM behavior is unchanged.
