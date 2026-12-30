# Bounded private production tick

Run the existing production pipeline through a single restart-safe tick. This
is a scheduler interface, not a live provider quota reader or semantic model.

```sh
python -m creator_studio.ltx25_autopilot PRIVATE_ROOT PROJECT_ID \
  --policy owner-policy.json --quota fresh-quota.json
```

The owner-provisioned private policy contains exactly:

- project_id: the immutable ledger project ID.
- expires_at: Unix timestamp in seconds.
- max_project_seconds: conservative project-wide cap (including existing
  attempts, even failed or unresolved submissions).
- free_reserve_seconds: free GPU seconds kept unused.
- provider: pinned owner, code_sha, cache_dataset and cache_mount; optionally
  bundle_dataset and bundle_mount if that exact prepared job is mounted.
- openings: map from opening scene ID to {path, sha256} of reviewed keyframes.
- narrations: private narration manifest path, or null until ready.

The trusted scheduler supplies a real provider observation in the existing
quota schema. The tick validates age and stopped-session state, then limits
the effective allocation by the project budget and retained free reserve.
The ledger rechecks the project cap and authorization expiry transactionally
before recording an intent. Every reserved attempt conservatively consumes
its maximum possible allocation, not its measured GPU usage.

The tick returns an action and never loops, retries failed renders, purchases
capacity, or publishes. Schedule a subsequent tick only when due, with an
actual fresh observation for a new submission. Existing jobs can be polled
and retrieved without new quota, even after policy expiry. A successful
retrieval returns evidence/contact-sheet paths. A trusted reviewer must
inspect the actual moving clip, planned action and evidence and supply
`--review-response reviewed.json` using the source-bound review schema.
Only accepted clips extend the ordered story; uncertain reviews hold. An
accepted clip becomes the next shot's exact predecessor on a later tick.
Once all shots are approved, the existing private assembly step runs when
narrations are supplied. Publication remains a separate release gate.

The adapter still requires a valid authenticated Kaggle CLI, verified private
model cache, and a matching mounted input if inline source is too large.
Do not treat a stale or invented quota or an untrusted reviewer response as
authorization. The CLI does not expose a verified remaining-quota observation
in this implementation; the scheduler integration must supply it separately.
The project cap is enforced for autopilot dispatches, not a global account
cap across unrelated tooling; do not submit manual jobs concurrently.

Test with the simulated transport (no GPU, network or paid services):

```sh
PYTHONPATH=.:tests python -m unittest discover -s tests -p test_ltx25_autopilot.py
```
