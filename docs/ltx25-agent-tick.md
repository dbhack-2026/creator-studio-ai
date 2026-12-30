# Trusted agent scheduler bridge

The controller has two independent inputs: an authenticated observation of
Kaggle's visible GPU balance and an independent account-wide session check.
A quota panel is not a session list. Never silently treat an unknown session
as stopped. Do not obtain private API tokens or use undocumented endpoints.

The private observation JSON is:
```json
{
  "owner": "YOUR_KAGGLE_ACCOUNT",
  "source": "kaggle_authenticated_gpu_quota_panel",
  "gpu_quota_text": "20h 33m available of 30h",
  "observed_at": 0,
  "sessions_observed_at": 0,
  "session_state": "unknown"
}
```
The displayed balance here is just an example; the two timestamps must be
actual observation times in Unix seconds. Both inputs expire in 300 seconds.
The normalizer reserves one display unit to account for rounding and passes
the older timestamp to the existing budget gate. The caller must verify
account identity and all active sessions, independently of the ledger.

```sh
python -m creator_studio.ltx25_agent_tick PRIVATE_ROOT PROJECT_ID \
  --policy owner-policy.json --observation observed-quota.json
```

When an existing job is retrieved, the CLI emits a private review request
with its exact source path, frame evidence, planned action and required
judgments. The caller must inspect the moving video (not the grid alone)
using its already-authorized reviewer. A returned response can be supplied
as `--review-response reviewed.json` on the next tick. Never log private
media paths publicly or transfer media to an unapproved provider.

A trusted in-process scheduler may instead call
`tick(adapter, project, policy=policy, observation=observation, reviewer=callback)`.
The callback is responsible for the real video model/tool invocation and its
timeout, permissions and free-resource limit. The bridge has no model API
or billing credential and cannot itself launch a browser. It atomically
claims the evaluation, verifies source bytes and response bindings, saves the
response, and applies the existing quality gate. Uncertain verdicts reuse
the same review rather than calling the model again; interrupted calls hold
until an explicitly reviewed response is supplied. Do not remove a claim to
force a retry. A trusted operator may provide a new explicit response after
inspection. The next shot is dispatched only on a later tick with a fresh
stopped-session observation and authorized project budget.

The current live dashboard uses an hours/minutes text format. Any change to
that format must be validated before launching jobs. The bridge does not
assume a quota from the account's historic usage or a local GPU device check.

The actual scheduled browser/reviewer integration remains an external
trusted client; this module does not implement unattended authenticated
browser control or a purchased model endpoint. No worker configuration,
media quality profile, or publication logic changes.

Tests: `PYTHONPATH=.:tests python -m unittest test_ltx25_agent_tick`.

## Official API quota integration

The authenticated official CLI quota command can replace the dashboard
balance reading. A 72-second rounding reserve is applied and a stale or
wrong-account observation holds. This is not an account-wide session API.
Read-only GitHub Actions checks the approved cache's five reported sizes
(no model bytes downloaded), verifies whether the conservative remaining
quota supports one cold shot, and checks at most five recent Creator batch
notebook version-1 statuses. Missing or ambiguous statuses are reported as
holds; even terminal batch statuses never prove interactive sessions stopped.
No dispatch is enabled in the public workflow and no private metadata is
printed or uploaded.

On the trusted persistent production host:

```sh
python -m creator_studio.ltx25_agent_tick PRIVATE_ROOT PROJECT_ID \
  --policy owner-policy.json --api-quota --session-observation sessions.json
```

The independently observed private sessions JSON must have exactly owner,
source (kaggle_authenticated_all_sessions_panel), observed_at (Unix seconds),
and session_state (stopped, running, unknown). Both observations must be
fresh (maximum 300 seconds). Never synthesize a stopped observation from the
batch status results. If no session evidence is available, omit the option:
the controller holds new submissions while existing attempts remain
reconcilable. Existing worker settings and per-project reserve remain intact.

The official CLI does not document comprehensive interactive session
enumeration or cancellation. Fully unattended cold dispatch still requires
a trustworthy account-wide session observer, persistent private controller
state and a live GPU validation. No hidden web endpoints are used.

## Controller recovery and existing-only restart

The scheduler opens the existing ledger only: neither a missing directory nor
a missing/empty database may silently give the scheduler a fresh attempt
budget. Existing database schema and SQLite quick check must pass. If the
database vanishes, subsequent transactions use SQLite read/write-only open
mode and fail rather than recreate it. Restore only from an independently
verified private checkpoint of the same account/project and exact assets.
Quota/session reads are deferred when an existing attempt requires
reconciliation, retrieval, review or assembly; an outage must not obscure
those existing tasks.

The separate read-only controller discovery workflow queries recent exact
worker version 1 statuses and distinguishes NOT_FOUND, auth, timeout and
unknown responses without exposing private notebook identifiers. Observed
active jobs are not masked by missing siblings. It checks the known existing
CPU controller's latest saved run and file listing solely for discovery:
visible ledger metadata is NOT proof of a consistent or restorable state.
No source, ledger or media data is downloaded, copied to GitHub, or uploaded.
An exact private checkpoint with pinned version, policy, artifact hashes and
independent session evidence is required before unattended dispatch.
Neither an absent saved output nor a 404 authorizes duplicate submission.

## Private extracted-checkpoint recovery

Kaggle's browser upload may unpack `controller-state.zip` into a
`controller-state/` directory. With an independently recorded manifest hash
and the exact pinned private dataset version mounted, validate and recover to
an unused private staging root on CPU only:

```sh
python -m creator_studio.kaggle_state_restore \
  --source MOUNTED_DATASET_ROOT --destination NEW_ISOLATED_RECOVERY_ROOT \
  --manifest-sha256 INDEPENDENTLY_VERIFIED_MANIFEST_SHA256
```

Recovery verifies the complete inventory, per-file hashes, bounded size,
canonical paths, and SQLite integrity/foreign keys and ledger counts. It never
recreates the live controller, overwrites an existing destination, merges
validation ledgers, restores an owner policy, or authorizes dispatch. The
result is **metadata-only**; independently reconcile exact provider attempt
status, prior assets and permissions before promoting any recovered state.
An unresolved validation job is not permission to launch a replacement.
