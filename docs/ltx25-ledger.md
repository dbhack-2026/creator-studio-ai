# Resumable sequential production ledger (P0)

The local ledger is the durable coordination layer between the existing LTX-2.5
story supervisor, private intake/continuity review, and a future Kaggle adapter.
It does not launch jobs, fetch provider state, assume a quota, or publish.
No credentials or media bytes are stored in SQLite.

## Deployment

Use one owner-only persistent directory per GPU account (Linux, local filesystem
with reliable SQLite locking), and the same existing private video asset store.
Retain both directories between agent runs. A scratch workspace that is deleted
between runs is not persistent. No cloud storage is provisioned by this feature.

```bash
export CREATOR_CLOUD=0
export CREATOR_VIDEO_ROOT=/path/to/private/video-assets
export CREATOR_LTX25_LEDGER_ROOT=/path/to/private/production-ledger
mkdir -m 700 -p "$CREATOR_LTX25_LEDGER_ROOT"
python -m creator_studio.ltx25_ledger --root "$CREATOR_LTX25_LEDGER_ROOT" --help
```

Every bundle and receipt is a canonical relative path under the ledger directory.
Use the existing story production and private intake commands to stage those
files. Keep approved media and manifests intact; acceptance is revalidated
against the original bytes and predecessor tail, not merely a database flag.
The ledger automatically creates its private database with durable transactions.
It refuses changed asset stores, unsafe paths and cloud execution.

## Workflow

1. `create story.json` registers the validated immutable story; identical stories
   return the same project ID. `status PROJECT_ID` returns prior attempts,
   transition history, and the next supervisor decision.
2. Stage exactly the next shot using the existing production resume contract.
   On a fresh actual provider quota observation with a stopped GPU, use
   `reserve PROJECT_ID bundle --quota quota.json --opening-approved` (pass opening
   approval only if actually reviewed). The quota JSON contains
   `free_seconds`, `observed_at` (UTC Unix seconds), and `session_state`.
   When `new_intent` is true, an intent has committed before any provider call.
   A future adapter must recheck provider authorization, quota and worker preflight
   before dispatch. Never reuse the ticket or automatically resend a request.
3. Record actual provider observations via `observe ATTEMPT_ID --state STATE
   --provider-id ID --evidence "observation"`. A missing submission
   acknowledgement is `unknown` without an ID; reconcile with the provider
   before any further GPU request. Provider IDs are immutable once bound.
4. After actual success, privately stage the validated intake receipt, then
   `review ATTEMPT_ID receipt.json --visual pass --action pass --evidence "review"`
   only when the clip genuinely passes both gates; use `fail` for either failed
   gate. Automated technical validation is not an independent semantic review.
5. Failed/rejected attempts remain held until the provider is confirmed stopped
   and an operator records `resolve ATTEMPT_ID --provider-stopped --evidence
   "reconciliation"`. Unbound ambiguous intentions also require
   `--no-submission-confirmed` after explicit verification. Never use these flags
   to guess. A retry requires a new bundle identity and fresh quota.
6. A completed, fully reviewed story exposes `assembly-inputs PROJECT_ID`.
   Pass the verified prefixes to the existing private assembly workflow. Final
   film review and explicit publication authorization remain separate.

Every subcommand follows `python -m creator_studio.ltx25_ledger --root ROOT`.
The Python `Ledger` methods expose the same operations for an adapter.

## Guarantees and boundaries

- A transactional unique index allows one unresolved attempt across projects,
  even when concurrent callers race. State survives process termination when the
  same database and files are retained. An ambiguous submission never self-expires.
- Each scene has at most two attempts; repeated identical job digests are refused.
  The database is bounded (eight projects, bounded manifests and observation
  histories, SQLite page cap). No automatic deletion or retry occurs.
- Provider observations and editorial decisions are attestations, not a live
  provider API verification. The guarantee is for cooperating clients using the
  same database, not separately launched notebooks, other databases or devices.
  Only a future live adapter can reconcile provider state and handle upload/download.
- No GPU allocation, paid resource, external storage, YouTube upload or public
  exposure is performed. Tests use synthetic local fixtures and simulated provider
  state, including a real process exit and simultaneous reservation attempts.
