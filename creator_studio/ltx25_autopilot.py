"""One bounded private production tick, with expiring project-level authorization.

A trusted scheduler supplies a real fresh free-quota observation and an optional
source-bound editorial response. No quota scraping, model API purchase, retry,
or publishing is performed here. A successful review advances on the next tick.
"""
import argparse
import hashlib
import json
import math
import time

from . import (kaggle_ltx25_adapter as kaggle, ltx25_flow as flow,
               ltx25_ledger as jobs, ltx25_supervisor as supervisor)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def tick(adapter, project, *, policy, quota=None, review_response=None):
    """Advance one step using a private policy provisioned by the owner.

    The scheduler must be trusted and the policy must not come from a render
    worker, generated prompt, or a public endpoint. Existing attempts are
    reconciled even if the launch policy expires. No new job follows a hold.
    """
    ledger = adapter.ledger
    base = {"project_id": project, "published": False, "gpu_started": False}
    required = {"project_id", "expires_at", "max_project_seconds",
                "free_reserve_seconds", "provider", "openings", "narrations"}
    if (not isinstance(policy, dict) or set(policy) != required
            or policy["project_id"] != project
            or type(policy["expires_at"]) not in (int, float)
            or not math.isfinite(policy["expires_at"])
            or type(policy["max_project_seconds"]) is not int
            or not 0 < policy["max_project_seconds"] <= 7*86400
            or type(policy["free_reserve_seconds"]) is not int
            or not 0 <= policy["free_reserve_seconds"] <= 7*86400
            or not isinstance(policy["openings"], dict)):
        raise ValueError("Invalid project authorization")
    config = policy["provider"]
    fields = {"owner", "code_sha", "cache_dataset", "cache_mount"}
    if not isinstance(config, dict) or set(config) not in (fields, fields | {"bundle_dataset", "bundle_mount"}):
        raise ValueError("Invalid pinned provider configuration")
    status = ledger.status(project)
    decision = status["decision"]
    action = decision["action"]
    if action in ("MONITOR_EXISTING_JOB", "RECONCILE_EXISTING_JOB", "RETRIEVE_AND_REVIEW_SHOT"):
        return flow.advance(adapter, project, read_provider=True,
                            review_response=review_response)
    if action == "ASSEMBLE_AND_REVIEW_PRIVATE_FILM":
        return flow.advance(adapter, project, narrations=policy["narrations"])
    if action not in ("OBSERVE_PROVIDER_QUOTA", "REQUEST_CHAPTER_OPENING_KEYFRAME"):
        return {**base, **decision}
    if time.time() >= policy["expires_at"]:
        return {**base, "action": "HOLD_EXPIRED_PROJECT_AUTHORIZATION"}
    opening = None
    if decision["chapter_shot_index"] == 0:
        asset = policy["openings"].get(decision["scene_id"])
        if asset is None:
            return {**base, **decision}
        if not isinstance(asset, dict) or set(asset) != {"path", "sha256"}:
            raise ValueError("Invalid approved keyframe binding")
        opening = asset["path"]
        if digest(ledger._path(opening)) != asset["sha256"]:
            raise ValueError("Approved keyframe changed")
    # Validate the actual observation before deriving a smaller dispatch ceiling.
    observed = ledger.status(project, quota=quota, keyframe_ready=opening is not None)["decision"]
    if observed["action"] != "PREPARE_NEXT_SHOT_ONLY":
        return {**base, **observed}
    with ledger._transaction() as db:
        reserved = sum(min(supervisor.worker.MAX_SESSION_SECONDS, json.loads(row[0])["free_seconds"])
                       for row in db.execute("SELECT quota FROM attempts WHERE project_id=?", (project,)))
    remaining = policy["max_project_seconds"] - reserved
    if remaining < observed["required_seconds"]:
        return {**base, "action": "HOLD_PROJECT_GPU_BUDGET", "reserved_seconds": reserved}
    effective = {**quota, "free_seconds": min(quota["free_seconds"] - policy["free_reserve_seconds"], remaining)}
    if effective["free_seconds"] < observed["required_seconds"]:
        return {**base, "action": "HOLD_FREE_QUOTA_RESERVE"}
    prepared = flow.advance(adapter, project, opening=opening, quota=effective)
    if prepared["action"] != "AWAIT_SUBMISSION_AUTHORIZATION":
        return prepared
    if time.time() >= policy["expires_at"]:
        return {**base, "action": "HOLD_EXPIRED_PROJECT_AUTHORIZATION"}
    if opening is not None and digest(ledger._path(opening)) != asset["sha256"]:
        raise ValueError("Approved keyframe changed during preparation")
    result = adapter.submit(project, prepared["bundle"], quota=effective,
                            authorized=True, opening_approved=opening is not None,
                            max_project_seconds=policy["max_project_seconds"],
                            authorization_expires_at=policy["expires_at"], **config)
    # A lost acknowledgement can mean a running job. Do not report it as stopped.
    return {"project_id": project, "published": False, **result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root")
    parser.add_argument("project")
    parser.add_argument("--policy", required=True, help="Private owner-authorized policy JSON")
    parser.add_argument("--quota", help="Trusted freshly observed quota JSON")
    parser.add_argument("--review-response", help="Trusted source-bound editorial response JSON")
    args = parser.parse_args()
    ledger = jobs.Ledger(args.root)
    policy = jobs._read_json(ledger._path(args.policy))
    quota = jobs._read_json(ledger._path(args.quota)) if args.quota else None
    print(json.dumps(tick(kaggle.Adapter(ledger), args.project, policy=policy,
                          quota=quota, review_response=args.review_response), indent=2))


if __name__ == "__main__":
    main()
