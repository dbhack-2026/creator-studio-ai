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
