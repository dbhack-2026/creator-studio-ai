# Phase 4: storage-free CI and editorial quality

This increment keeps the existing local/VM runtime intact. It adds automatic CI on main pushes and pull requests using standard Ubuntu runners, plus manual execution. The workflow installs dependencies without persistent pip caching and produces no uploaded artifacts, caches, releases, external registry images, or deployment. Tests render short 360p temporary videos on the runner and discard them when it ends. Logs still follow GitHub retention policies. Public repository standard runner usage is free under GitHub's current billing rules; do not upgrade the account.

## Editing improvements
- Punctuation-aware phrase captions, up to six words and approximately 48 characters per cue (single very long tokens may exceed the target); wrapped lines, escaped formatting, and continuous proportional scene timings. These are still estimated timings, not forced alignment.
- Four coherent accent palettes and four duration-aware motion treatments for generated cards; stock clips are not artificially zoomed.
- A real four-scene render regression test plus unit tests. No AI service, stock API or publishing is invoked by the new tests.
- This is a prototype improvement, not cinematic footage generation or a finished creator product.

## Hosting decision
Keep the runtime independent of hosting until a payment-method-free account is verified. Google Cloud Starter Tier is promising for eligible personal accounts, but Google manages IAM and pre-enables only supported APIs. Cloud Run Jobs and the previous separate GCS bucket/service-account architecture are not established as available; do not run the full-billing deployment script on a Starter Tier project. Render's free web service has 0.1 CPU, 512 MB and an ephemeral filesystem; not suitable for our durable renderer. Railway has a no-card Free plan with resource limits and sleeping services; check actual entitlement and memory before trying it. Hugging Face currently documents a paid-plan requirement for new compute Spaces. No host has been authorized or deployed.

Sources:
- https://docs.github.com/en/actions/concepts/billing-and-usage
- https://docs.cloud.google.com/docs/starter-tier
- https://render.com/docs/free
- https://render.com/docs/compute-plans
- https://docs.railway.com/pricing/free-plan
- https://huggingface.co/docs/hub/spaces-overview

## Remaining work
A durable remote worker, private storage, supported owner OAuth, application integration, live host validation, creator-facing storyboard/metadata tooling, improved local voice and genuine media sourcing remain separate milestones. No payment changes, cloud resources or YouTube publishing are authorized by this increment.

## Compact hosting candidate

See [compact hosting profile](COMPACT_HOSTING.md). The payment-method-free pilot now has strict low-resource limits in code. Actual free-host RAM and persistence validation remains pending.
