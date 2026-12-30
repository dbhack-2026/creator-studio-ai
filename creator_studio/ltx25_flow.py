"""Advance one private project. No automatic retries, review decisions or publication.

python -m creator_studio.ltx25_flow ROOT PROJECT_ID [--read-provider]
    [--quota quota.json] [--opening approved.png] [--narrations voices.json]
    [--authorize-job JOB_SHA256 --provider private-config.json]
Paths are relative to the private ledger. Run after a provider event or review.
Only supply a reviewed opening for the current chapter. Pass fresh quota before
preparing a bundle. Dispatch requires authorization for that exact job and adapter config
(owner, code_sha, cache_dataset, cache_mount, optional bundle_dataset and
bundle_mount). No credentials in config. The default is offline preparation.
"""
import argparse
import json
import tempfile
from pathlib import Path

from . import (kaggle_ltx25_adapter as kaggle, ltx25_assembly as assembly,
               ltx25_ledger as jobs, ltx25_production as production,
               ltx25_story as story)


def advance(adapter, project, *, read_provider=False, quota=None, opening=None,
            narrations=None, authorize_job=None, provider=None):
    ledger = adapter.ledger
    if (authorize_job is None) != (provider is None):
        raise ValueError("Supply both exact job authorization and provider config")
    status = ledger.status(project, quota=quota, keyframe_ready=opening is not None)
    decision = status["decision"]
    action = decision["action"]
    base = {"project_id": project, "gpu_started": False, "published": False}
    if action in ("MONITOR_EXISTING_JOB", "RECONCILE_EXISTING_JOB",
                  "RETRIEVE_AND_REVIEW_SHOT") and decision.get("provider_job_id"):
        attempt, = [row for row in status["attempts"]
                    if row["provider_id"] == decision["provider_job_id"]]
        aid = attempt["id"]
        if read_provider is not True:
            return {**base, **decision, "attempt_id": aid}
        current = adapter.poll(aid, authorized=True)
        if current["state"] == "succeeded":
            return {**base, **adapter.retrieve(aid, authorized=True), "attempt_id": aid,
                    "scene_id": attempt["scene"], "job_sha": attempt["job_sha"]}
        refreshed = ledger.status(project)["decision"]
        return {**base, "action": refreshed["action"], "observed_attempt": aid,
                "observed_state": current["state"]}
    if action == "ASSEMBLE_AND_REVIEW_PRIVATE_FILM" and narrations is not None:
        with adapter._lock():
            inputs = ledger.assembly_inputs(project)
            voices = assembly._read_json(ledger._path(narrations))
            target = ledger.root / (project + ".mp4")
            if target.exists() or target.is_symlink():
                return {**base, "action": "HOLD_EXISTING_EXPORT"}
            report = assembly.assemble_story(inputs["story"], inputs["reviewed_prefixes"],
                                             voices, target)
            return {**base, "action": "REVIEW_PRIVATE_FILM", "video": target.name,
                    "report": report}
    if action != "PREPARE_NEXT_SHOT_ONLY":
        return {**base, **decision}
    with ledger._transaction() as db:
        plan = ledger._project(db, project)
        prefixes = ledger._prefixes(db, project, plan)
        current = ledger._decision(db, project, plan, prefixes, quota, opening is not None)
        if current["action"] != action or current["scene_id"] != decision["scene_id"]:
            return {**base, "action": "REFRESH_PROJECT_STATE"}
        chapter = current["chapter_index"]
        direction = production.plan_story(plan, free_seconds=0)["chapters"][chapter]["direction"]
        keyframe = ledger._path(opening) if opening is not None else None
        with tempfile.TemporaryDirectory(dir=ledger.root) as tmp:
            candidate = Path(tmp) / "bundle"
            job = production.resume(direction, prefixes[chapter], candidate, keyframe=keyframe)["job"]
            if db.execute("SELECT 1 FROM attempts WHERE job_sha=?", (job["job_sha256"],)).fetchone():
                return {**base, "action": "HOLD_PREVIOUS_ATTEMPT"}
            dest = ledger.root / ("prepared-" + job["job_sha256"])
            if dest.exists() or dest.is_symlink():
                if story.load_bundle(ledger._path(dest.name)) != job:
                    raise ValueError("Prepared bundle changed")
            else:
                candidate.rename(dest)
    if authorize_job is not None:
        if authorize_job != job["job_sha256"]:
            raise ValueError("Authorization differs from prepared job")
        config = assembly._read_json(ledger._path(provider))
        required = {"owner", "code_sha", "cache_dataset", "cache_mount"}
        if not isinstance(config, dict) or set(config) not in (
                required, required | {"bundle_dataset", "bundle_mount"}):
            raise ValueError("Invalid provider configuration")
        return adapter.submit(project, dest.name, quota=quota, authorized=True,
                              opening_approved=opening is not None, **config)
    return {**base, "action": "AWAIT_SUBMISSION_AUTHORIZATION",
                    "job_sha": job["job_sha256"],
                    "bundle": dest.name, "scene_id": current["scene_id"],
                    "required_seconds": current["required_seconds"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root")
    parser.add_argument("project")
    parser.add_argument("--read-provider", action="store_true")
    parser.add_argument("--quota")
    parser.add_argument("--opening")
    parser.add_argument("--narrations")
    parser.add_argument("--authorize-job")
    parser.add_argument("--provider")
    args = parser.parse_args()
    ledger = jobs.Ledger(args.root)
    quota = jobs._read_json(ledger._path(args.quota)) if args.quota else None
    print(json.dumps(advance(kaggle.Adapter(ledger), args.project,
                             read_provider=args.read_provider, quota=quota,
                             opening=args.opening, narrations=args.narrations,
                             authorize_job=args.authorize_job, provider=args.provider), indent=2))


if __name__ == "__main__":
    main()
