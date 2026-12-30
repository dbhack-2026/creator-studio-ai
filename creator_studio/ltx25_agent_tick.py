"""Trusted scheduler bridge for Kaggle dashboard observations and video review.

No private provider API, browser credentials, paid model, or automatic publish.
The caller observes the authenticated dashboard and all sessions separately,
and supplies a trusted video-review callback (or explicit reviewed response).
"""
import argparse
import json
import math
import re
import time
import os

from . import (ltx25_autopilot as autopilot, ltx25_ledger as jobs,
               ltx25_review as review, video_asset, generative_shot as worker,
               kaggle_ltx25_adapter as kaggle, ltx25_supervisor as supervisor,
               kaggle_api_observation as api_observation)

QUOTA_PATTERN = re.compile(r"(\d{1,3})h(?: ([0-5]?\d)m)? available of (\d{1,3})h")


def normalize_observation(observation, owner, *, now=None):
    """Convert the visible GPU balance to a conservative fresh snapshot.

    A quota reading alone is never evidence that all account sessions stopped.
    The trusted observer attests to both separately; any ambiguity holds.
    """
    now = time.time() if now is None else now
    fields = {"owner", "source", "gpu_quota_text", "observed_at",
              "sessions_observed_at", "session_state"}
    if (not isinstance(observation, dict) or set(observation) != fields
            or observation["owner"] != owner
            or observation["source"] != "kaggle_authenticated_gpu_quota_panel"
            or observation["session_state"] not in ("stopped", "running", "unknown")):
        raise ValueError("Invalid or wrong-account dashboard observation")
    for key in ("observed_at", "sessions_observed_at"):
        value = observation[key]
        if (type(value) not in (int,float) or not math.isfinite(value)
                or not 0 <= now-value <= supervisor.MAX_QUOTA_AGE_SECONDS):
            return None
    raw = observation["gpu_quota_text"]
    match = QUOTA_PATTERN.fullmatch(raw.strip()) if isinstance(raw, str) else None
    if match is None:
        raise ValueError("Unrecognized GPU balance; do not infer quota")
    hours, minutes, total = match.groups()
    shown = int(hours)*3600 + int(minutes or 0)*60
    if not 0 < int(total) <= 168 or shown > int(total)*3600:
        raise ValueError("Impossible GPU quota")
    # The displayed balance may be rounded. Keep one display unit unspent.
    margin = 60 if minutes is not None else 3600
    return {"free_seconds":max(0, shown-margin),
            "observed_at":min(observation["observed_at"], observation["sessions_observed_at"]),
            "session_state":observation["session_state"]}


def review_request(ledger, result):
    """Resolve exact private MP4 and hash-bound review evidence for a reviewer."""
    report = jobs._read_json(ledger._path(result["quality_evidence"]))
    expected = worker._digest(worker._canonical({k:v for k,v in report.items() if k!="evidence_sha256"}))
    if (report["evidence_sha256"] != expected or report["job_sha256"] != result["job_sha"]
            or report["scene_id"] != result["scene_id"]
            or not re.fullmatch(r"[0-9a-f]{64}", report["source_sha256"])):
        raise ValueError("Unexpected source-bound review evidence")
    sheet = ledger._path(result["contact_sheet"])
    source = video_asset._root()/(report["source_sha256"]+".mp4")
    if (worker._digest(video_asset._read(source)) != report["source_sha256"]
            or autopilot.digest(sheet) != report["contact_sheet_sha256"]):
        raise ValueError("Review media changed")
    return {"report":report, "video_path":str(source), "contact_sheet_path":str(sheet),
            "instructions":"Inspect actual moving clip against planned action and anchor. Review all five checks; uncertainty holds. Return exact structured review response."}


def tick(adapter, project, *, policy, observation=None, api_snapshot=None, sessions=None,
         reviewer=None, review_response=None):
    """At most one review invocation or GPU dispatch per scheduler tick.

    The trusted reviewer callback must be bounded and use already-authorized
    resources. Its result is immutable and reused across restarts. An interrupted
    reviewer call holds for reconciliation rather than spending credits twice.
    """
    owner = policy["provider"]["owner"]
    if observation is not None and (api_snapshot is not None or sessions is not None):
        raise ValueError("Choose one trusted quota source")
    if api_snapshot is not None:
        quota = api_observation.combine(api_snapshot, sessions, owner=owner)
    else:
        quota = normalize_observation(observation, owner) if observation is not None else None
    result = autopilot.tick(adapter, project, policy=policy, quota=quota,
                            review_response=review_response)
    if result.get("action") != "AWAIT_REVIEW":
        return result
    ledger = adapter.ledger
    request = review_request(ledger, result)
    packet = ledger._path(result["quality_evidence"]).parent
    response_path = packet/"agent-review.json"
    claim = packet/"agent-review-claimed"
    if response_path.exists() or response_path.is_symlink():
        saved = jobs._read_json(ledger._path(str(response_path.relative_to(ledger.root))))
        review.evaluate(request["report"], saved)
    elif reviewer is None:
        return {**result, "review_request":request}
    else:
        # Atomic claim ensures simultaneous schedulers cannot duplicate
        # external review calls. Never retry uncertain/invalid results.
        try:
            fd = os.open(claim, os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW, 0o600)
        except FileExistsError:
            return {**result,"action":"HOLD_REVIEW_CALL_UNRESOLVED"}
        with os.fdopen(fd,"w") as stream:
            stream.write(request["report"]["evidence_sha256"])
            stream.flush()
            os.fsync(stream.fileno())
        fd = os.open(packet,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try: os.fsync(fd)
        finally: os.close(fd)
        try:
            saved = reviewer(request)
            review.evaluate(request["report"], saved)
            # Verify the input bytes again before storing/using the response.
            review_request(ledger,result)
            review._preserve(response_path,worker._canonical(saved))
            with response_path.open("rb") as f: os.fsync(f.fileno())
        except Exception:
            return {**result,"action":"HOLD_REVIEW_CALL_UNRESOLVED"}
    # Apply the exact saved response via the existing ledger quality gate.
    return autopilot.tick(adapter, project, policy=policy,
                          review_response=str(response_path.relative_to(ledger.root)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root")
    parser.add_argument("project")
    parser.add_argument("--policy", required=True)
    quota_sources = parser.add_mutually_exclusive_group()
    quota_sources.add_argument("--observation")
    quota_sources.add_argument("--api-quota", action="store_true", help="Read fresh quota via official CLI")
    parser.add_argument("--session-observation", help="Independent trusted account-wide session observation")
    parser.add_argument("--review-response")
    args = parser.parse_args()
    ledger = jobs.Ledger(args.root, existing_only=True)
    policy = jobs._read_json(ledger._path(args.policy))
    observation = jobs._read_json(ledger._path(args.observation)) if args.observation else None
    if args.session_observation and not args.api_quota:
        parser.error("--session-observation requires --api-quota")
    adapter = kaggle.Adapter(ledger)
    # A quota or session-observation outage must not prevent reconciliation of
    # an already submitted worker, retrieval, review, or CPU assembly.
    snapshot, sessions = None, None
    if args.api_quota and ledger.status(args.project)["decision"]["action"] in (
            "OBSERVE_PROVIDER_QUOTA", "REQUEST_CHAPTER_OPENING_KEYFRAME"):
        try:
            snapshot = api_observation.quota_snapshot(adapter.cli, policy["provider"]["owner"])
            if args.session_observation:
                sessions = jobs._read_json(ledger._path(args.session_observation))
        except Exception:
            snapshot, sessions = None, None
    print(json.dumps(tick(adapter,args.project,policy=policy,
                          observation=observation,api_snapshot=snapshot,sessions=sessions,
                          review_response=args.review_response),indent=2))


if __name__ == "__main__":
    main()
