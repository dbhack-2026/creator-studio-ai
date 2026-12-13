# Phase 3 — protected cloud deployment candidate

Research checked 2026-12-13. No resources were provisioned; no paid service is required by the default stack.

## Free-tier selection and cost guardrails

OCI Always Free A1 documentation currently lists 1,500 OCPU hours and 9,000 GB-hours per month (2 OCPUs / 12 GB RAM) and 200 GB total free block storage. Use a single A1.Flex instance in the home region, at most 2 OCPUs / 12 GB and a 50 GB boot volume, only if the console shows Always Free eligibility and estimated zero cost. Existing allocations count against the same allowance. Do not upgrade the account, use trial-only shapes, attach GPUs, add a paid load balancer or purchase storage. Free capacity is not guaranteed; idle VMs may be reclaimed. Back up important videos off-host. Verify public IPv4 and egress charges in the console before proceeding; DNS domain registration is not included. Stop if any resource is not confirmed free.

- OCI: https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm
- GCP e2-micro is small and billed outside quotas: https://docs.cloud.google.com/free/docs/free-cloud-features
- HF new compute Spaces require paid plan even with CPU Basic hardware: https://huggingface.co/docs/hub/en/spaces-overview

Budget alerts are not hard spending caps. No Terraform apply, paid resource provisioning, automatic cloud account upgrade or paid API is included. Use a non-upgraded free tenancy and check billing/quotas. Application limits do not enforce provider bills or egress quotas.

## Setup on an existing free Ubuntu ARM64 VM

1. Confirm the free-tier eligibility and available quota in your own OCI console before creating the VM. Use a supported Ubuntu ARM image. Install Docker Engine + Compose plugin from the official instructions: https://docs.docker.com/engine/install/ubuntu/ . Do not expose Docker's daemon remotely.
2. Allow inbound 443 and 80 for HTTPS certificate issuance and redirect. Restrict SSH to your own IP; do not open port 8000 or 8765. Use SSH keys, OS security updates and a firewall.
3. Point a DNS hostname you already control to the VM (free DNS is possible but not provisioned here). Ensure HTTPS certificate issuance works. Clone this public repository and cd into it.
4. Run:
   
       bash deploy/init-env.sh
       bash deploy/start.sh

   The first script generates two distinct random secrets in .env.cloud, which is ignored by Git. Never paste the contents in chat or commit them. The second script builds local images and starts a single application worker behind Caddy. It creates no cloud resource. Open https://YOUR_HOST/ and use Basic auth username studio and the owner password. The HTTPS /health endpoint is protected too.

5. In the dashboard submit a small eSpeak pilot. Verify completed video and captions. For generic MCP clients use HTTPS /mcp and Authorization: Bearer with the separate MCP token (not a URL parameter).
6. Optional: set PEXELS_API_KEY for free-quota stock; set CREATOR_ENABLE_KOKORO=1 and rebuild to install optional local TTS. Model downloads use storage/bandwidth and may fail on ARM; test separately. No paid generation API is configured.

## Authentication and ChatGPT

The unified app fails startup without a valid HTTPS origin and two distinct >=32-character credentials. Dashboard Basic auth and generic MCP bearer auth are protected by TLS. Requests with a foreign Origin, invalid Host, invalid credentials, non-JSON mutation body or >64 KiB body are rejected. Caddy terminates TLS; backend is not published. The deployment is single-owner, not a multi-tenant service.

ChatGPT does not accept arbitrary custom API keys for OAuth-linked plugins. Do NOT choose unauthenticated MCP or publish the owner token. For Phase 4, configure an established OAuth authorization provider with authorization code + S256 PKCE, exact registered ChatGPT callback, resource indicator/audience https://YOUR_HOST/mcp, and an RS256 JWT access token. The verifier is optional: set CREATOR_OAUTH_ISSUER, CREATOR_OAUTH_JWKS, CREATOR_OAUTH_SUB (exact owner subject), CREATOR_OAUTH_SCOPE. The app exposes protected-resource discovery and validates signature, issuer, audience, expiry, subject and scope. The external provider must publish its own discovery, handle registration and consent, and support the OpenAI client. Provider selection, provisioning, account eligibility and real ChatGPT OAuth flow are not verified. No OAuth service is spun up by default.

See https://developers.openai.com/plugins/build/auth and https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt .

## Resource budget

- One running render and at most one queued; persistent SQLite daily admission counts (UTC), 3 render attempts and 40 stock searches by default, counted even if attempts fail.
- 12 scenes, 240 narration words, up to 120 seconds measured speech/render duration, default 720p.
- 900-second child-process wall-clock timeout; process group killed on timeout on Linux. 6 GB memory, 1.75 CPU, 128 PIDs for the application container; proxy separately bounded.
- 4 GiB application data admission threshold; requires at least 1 GiB free disk. This is a soft admission guard, not a hard filesystem quota. In-flight files, model cache, backups, image layers and network egress are not included in this limit. Monitor the VM disk and configure filesystem quotas if needed.
- Render metadata, daily limits, video and SRT persist on the studio-data volume across restart. Intermediate files cleaned after cloud worker completion; partial outputs not served as completed. Interrupted jobs must be resubmitted. Keep only one application replica; no shared multi-worker queue.
- Caddy and model caches have separate persistent volumes. Logs rotate. No publishing tools.

To stop: docker compose --env-file .env.cloud -f deploy/compose.yaml down (without -v). Do not remove named volumes. When idle, bash deploy/backup.sh creates a consistent local data archive; copy it to a safe location off-host. Do not repeatedly back up onto the same full boot volume. Archive old job directories manually only with service stopped; preserve quota.sqlite3. The backup excludes credentials and model cache; protect credentials separately. Never run docker compose down -v unless intentionally deleting all data.

## Verification gates

Run python -m pytest -q in a Python environment with requirements installed. Test on the real ARM VM: HTTPS certificate and host/origin checks, wrong token, dashboard and MCP shared render status, restart persistence, limits, backup/restore, timeout cleanup, Kokoro inference if enabled, Pexels if enabled. The Docker/ARM/OAuth/MCP transport and end-to-end deployment are not proven by source review alone. Phase 4 requires a verified public HTTPS endpoint and OAuth compatibility. No workflow has been triggered automatically.

## Local focused test result

Seven focused auth and quota tests passed in a local copy of the relevant modules, after fixing an ASGI byte-header decoding bug found by the test run. This is not a complete checkout test; GitHub DNS access and the MCP SDK/Docker runtime were unavailable in the development container. The cloud image and live transport still need verification on a host. The default Docker command now requires the protected cloud configuration; use the documented local Python command for local-only mode.
