"""Pure, resumable production decisions; never launches a worker or publishes.

The calling service persists its exact input manifest and reconciles provider
receipts before calling again. All approved clips are revalidated via the
existing continuation gate. A decision is not an execution authorization.
"""
import hashlib
import json
import math
from pathlib import Path
from . import ltx25_production as production
from . import kaggle_ltx25 as worker

MAX_QUOTA_AGE_SECONDS = 300


def _decision(action, **detail):
    result = {"action": action, **detail, "network_calls": False,
              "gpu_started": False, "published": False}
    result["decision_sha256"] = hashlib.sha256(
        json.dumps(result, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return result


def decide(story, reviewed_prefixes, *, quota=None, now=None, task=None,
           keyframe_ready=False):
    """Select exactly one next action, or hold. No I/O beyond review verification.

    quota is a fresh observed provider snapshot: free_seconds, observed_at,
    session_state. A task is a durable, reconciled provider job record tied to
    the next scene. A missing/unknown job or provider state is never equivalent
    to an idle worker. The caller must retain pending submissions through
    interruption; no automatic retry is performed.
    """
    if story is None:
        if reviewed_prefixes or task is not None:
            raise ValueError("Cannot attach footage or jobs before story plan")
        return _decision("REQUEST_DIRECTOR_PLAN")
    plan = production.plan_story(story, free_seconds=0)
    chapters = plan["chapters"]
    if (not isinstance(reviewed_prefixes, list) or
            len(reviewed_prefixes) != len(chapters) or
            any(not isinstance(x, list) for x in reviewed_prefixes)):
        raise ValueError("Provide one ordered reviewed prefix per chapter")
    first_incomplete = None
    reviewed_count = 0
    for i, (chapter, prefix) in enumerate(zip(chapters, reviewed_prefixes)):
        if first_incomplete is not None:
            if prefix:
                raise ValueError("Later chapter cannot precede completed chapter")
            continue
        result = production.resume(chapter["direction"], prefix)
        reviewed_count += result["reused_shots"]
        if result["status"] == "next_shot_pending":
            first_incomplete = (i, result["next_scene_id"], len(prefix))
    common = {"story_title":plan["title"], "reviewed_shots":reviewed_count,
              "total_shots":plan["shot_count"]}
    if first_incomplete is None:
        if task is not None:
            return _decision("RECONCILE_EXISTING_JOB", **common)
        return _decision("ASSEMBLE_AND_REVIEW_PRIVATE_FILM", **common)
    i, scene_id, position = first_incomplete
    common.update(chapter_index=i, scene_id=scene_id, chapter_shot_index=position)
    # Never start another render while a submission may exist. Failed renders
    # wait for diagnosis/explicit bounded retry decision rather than looping.
    if task is not None:
        if (not isinstance(task, dict) or set(task) != {"scene_id","state","provider_job_id"}
                or task["scene_id"] != scene_id or not isinstance(task["provider_job_id"],str)
                or not task["provider_job_id"]):
            raise ValueError("Job must be bound to the exact next scene")
        state = task["state"]
        action = {"queued":"MONITOR_EXISTING_JOB","running":"MONITOR_EXISTING_JOB",
                  "succeeded":"RETRIEVE_AND_REVIEW_SHOT",
                  "failed":"HOLD_FOR_DIAGNOSIS",
                  "unknown":"RECONCILE_EXISTING_JOB"}.get(state)
        if not action:
            raise ValueError("Invalid job state")
        return _decision(action, provider_job_id=task["provider_job_id"], **common)
    if position == 0 and keyframe_ready is not True:
        return _decision("REQUEST_CHAPTER_OPENING_KEYFRAME", **common)
    # Fresh, confirmed stopped-provider observation is required for cold start.
    if (not isinstance(quota,dict) or set(quota)!={"free_seconds","observed_at","session_state"}
            or type(quota["free_seconds"]) is not int or not 0<=quota["free_seconds"]<=7*86400
            or type(quota["observed_at"]) not in (int,float)
            or type(now) not in (int,float) or not math.isfinite(now)
            or not math.isfinite(quota["observed_at"])
            or not 0<=now-quota["observed_at"]<=MAX_QUOTA_AGE_SECONDS):
        return _decision("OBSERVE_PROVIDER_QUOTA", **common)
    if quota["session_state"] != "stopped":
        return _decision("RECONCILE_PROVIDER_SESSION", **common)
    required = plan["cold_allocation_seconds_per_shot"]
    available = max(0,quota["free_seconds"]-math.ceil(now-quota["observed_at"]))
    if available < required or required > worker.MAX_SESSION_SECONDS:
        return _decision("HOLD_INSUFFICIENT_FREE_QUOTA", required_seconds=required,
                         observed_available_seconds=available, **common)
    return _decision("PREPARE_NEXT_SHOT_ONLY", required_seconds=required,
                     observed_available_seconds=available,
                     needs_verified_worker_submission=True, **common)


def release_decision(video, *, final_review, approved_sha256=None):
    """Keep release approval bound to exact private export, not a story title.

    This is an advisory gate: actual upload/YouTube status and approval of
    metadata/destination must still be handled by the publishing adapter.
    """
    path = Path(video)
    if not path.is_file() or path.is_symlink() or path.suffix.lower()!=".mp4":
        raise ValueError("Expected local private MP4")
    with path.open("rb") as f:
        digest = hashlib.file_digest(f,"sha256").hexdigest()
    if (not isinstance(final_review,dict) or set(final_review)!={"sha256","visual_pass","audio_pass","continuity_pass","rights_pass","disclosure_required"}
            or final_review["sha256"]!=digest
            or any(type(final_review[name]) is not bool for name in ("visual_pass","audio_pass","continuity_pass","rights_pass","disclosure_required"))
            or not all(final_review[name] for name in ("visual_pass","audio_pass","continuity_pass","rights_pass"))):
        return _decision("HOLD_FULL_FILM_REVIEW", video_sha256=digest)
    if approved_sha256 != digest:
        return _decision("AWAIT_EXPLICIT_PUBLICATION_APPROVAL", video_sha256=digest,
                         disclosure_required=final_review["disclosure_required"])
    return _decision("PREPARE_PUBLICATION_METADATA_FOR_APPROVAL",video_sha256=digest,
                     disclosure_required=final_review["disclosure_required"])
