"""CPU-only story production planning, reviewed-prefix reuse and quota estimates.

No rendering, network, publishing, or automatic retry. Human action completion
is a separate attestation, not inferred from visual quality or pixel motion.
"""
import argparse
import json
from pathlib import Path

from . import (generative_shot as worker, ltx25_story as ltx,
               ltx25_intake as intake, video_asset, visual_asset,
               kaggle_ltx25_prepare as budget, kaggle_ltx25_restore as restore)
from .scene_direction import prepare
from .scene_contract import _text


def plan_story(story, *, free_seconds, setup_seconds=restore.MIN_RESTORE_SECONDS):
    """Validate explicit progression and estimate one cold allocation per beat."""
    worker._local()
    if (not isinstance(story, dict) or
            set(story) != {"version", "title", "style", "chapters"} or
            type(story["version"]) is not int or story["version"] != 1):
        raise ValueError("Invalid story")
    if (type(free_seconds) is not int or not 0 <= free_seconds <= 7*86400
            or type(setup_seconds) is not int or setup_seconds < restore.MIN_RESTORE_SECONDS):
        raise ValueError("Use observed free quota and conservative setup allowance")
    title = _text(story["title"], "title", 130)
    style = _text(story["style"], "style", 500)
    if not isinstance(story["chapters"], list) or not story["chapters"]:
        raise ValueError("Explicit chapters required")
    chapters, ids, states = [], set(), set()
    for chapter in story["chapters"]:
        if not isinstance(chapter, dict) or set(chapter) != {"title", "cut_reason", "beats"}:
            raise ValueError("Chapter needs a title, cut reason and beats")
        name = _text(chapter["title"], "chapter", 25)
        cut = _text(chapter["cut_reason"], "cut reason", 250)
        previous = None
        rows, outcomes = [], []
        if not isinstance(chapter["beats"], list) or not 1 <= len(chapter["beats"]) <= 12:
            raise ValueError("Use 1–12 beats per continuous chapter")
        for beat in chapter["beats"]:
            if not isinstance(beat, dict) or set(beat) != {"scene", "start_state", "end_state", "completion_evidence"}:
                raise ValueError("Each beat needs explicit observable progression")
            start = _text(beat["start_state"], "start state", 120)
            end = _text(beat["end_state"], "end state", 120)
            evidence = _text(beat["completion_evidence"], "completion evidence", 120)
            if start.casefold() == end.casefold() or end.casefold() in states:
                raise ValueError("Repeated or unchanged end state")
            if previous is not None and start != previous:
                raise ValueError("Adjacent states must match within a chapter")
            scene = beat["scene"]
            if not isinstance(scene, dict):
                raise ValueError("Explicit scene required")
            row = dict(scene)
            if row.get("motion_required") is not True or row.get("seconds") != 2:
                raise ValueError("Use approved two-second motion profile")
            if len(str(row.get("narration", "")).split()) > 5:
                raise ValueError("Narration exceeds provisional two-second word budget")
            row["visual_beat"] = f"{row.get('visual_beat', '')} Begin: {start}. End: {end}."
            row["motion_intent"] = f"{row.get('motion_intent', '')} Show: {evidence}."
            rows.append(row)
            outcomes.append({"scene_id": row.get("scene_id"), "start_state": start,
                             "end_state": end, "completion_evidence": evidence})
            previous = end
            states.add(end.casefold())
        direction = prepare({"version":1, "title":f"{title} — {name}", "format":"landscape",
                             "style":style, "scenes":rows})
        for row in direction["scenes"]:
            if row["scene_id"] in ids:
                raise ValueError("Story scene identifiers must be globally unique")
            ids.add(row["scene_id"])
        chapters.append({"cut_reason":cut, "direction":direction, "outcomes":outcomes})
    count = len(ids)
    if not 15 <= count <= 30:
        raise ValueError("Production pilot must be 30–60 seconds (15–30 beats)")
    per = setup_seconds + budget.MIN_RENDER_SECONDS + restore.worker.RESERVE_SECONDS
    if per > restore.worker.MAX_SESSION_SECONDS:
        raise ValueError("One cold shot exceeds session cap")
    return {"version":1, "title":title, "chapters":chapters, "shot_count":count,
            "edit_seconds":2*count, "cold_allocation_seconds_per_shot":per,
            "cold_allocation_seconds_total":per*count, "free_seconds_observed":free_seconds,
            "fits_observed_quota":free_seconds >= per*count,
            "max_cold_shots_in_observed_quota":free_seconds//per,
            "status":"awaiting_assets_and_review", "narration_duration_measured":False,
            "render_authorized":False}


def _review(job, ref, *, visual_pass, action_pass, evidence):
    if type(visual_pass) is not bool or type(action_pass) is not bool:
        raise ValueError("Separate explicit visual and action judgments required")
    return {"job_sha256":job["job_sha256"], "source_sha256":ref["sha256"],
            "visual_pass":visual_pass, "action_pass":action_pass,
            "operator_evidence":_text(evidence, "review evidence", 250)}


def attest(direction, bundle, receipt, *, visual_pass, action_pass, evidence):
    """Bind explicit operator judgment to independently inspected source bytes."""
    job, ref, *_ = intake._result_for(direction, bundle, receipt)
    return _review(job, ref, visual_pass=visual_pass, action_pass=action_pass, evidence=evidence)


def _verified_prefix(direction, reviewed_prefix):
    """One shared verification gate for continuation and assembly."""
    worker._local()
    d = prepare(direction)
    if not isinstance(reviewed_prefix, list) or len(reviewed_prefix) > len(d["scenes"]):
        raise ValueError("Invalid reviewed prefix")
    if d["format"] != "landscape" or any(s["seconds"] != 2 or not s.get("motion_required") for s in d["scenes"]):
        raise ValueError("Use approved native motion profile")
    previous = None
    seen, bindings = set(), []
    for scene, item in zip(d["scenes"], reviewed_prefix):
        if not isinstance(item, (tuple, list)) or len(item) != 3 or not isinstance(item[2], dict):
            raise ValueError("Expected bundle, intake receipt and operator review")
        bundle, receipt, review = item
        job, ref, tail, *_ = intake._result_for(d, bundle, receipt)
        expected = _review(job, ref, visual_pass=review.get("visual_pass"),
                          action_pass=review.get("action_pass"), evidence=review.get("operator_evidence"))
        if review != expected or not review["visual_pass"] or not review["action_pass"]:
            raise ValueError("Hold: technical, visual and action review required")
        if job["scene_id"] != scene["scene_id"] or ref["sha256"] in seen:
            raise ValueError("Incorrect order or duplicate source")
        if previous is None:
            if job["predecessor"] is not None:
                raise ValueError("First beat may not have a predecessor")
        else:
            p_bundle, p_job, p_ref, p_tail = previous
            predecessor = {"job_sha256":p_job["job_sha256"], "video_sha256":p_ref["sha256"],
                           "frame_index":48, "review":"operator_attested_not_independently_verified"}
            if (job["predecessor"] != predecessor or
                    visual_asset._read(Path(bundle)/(job["anchor_sha256"]+".png")) != p_tail):
                raise ValueError("Incoming anchor differs from exact preceding tail")
        previous = (bundle, job, ref, tail)
        seen.add(ref["sha256"])
        bindings.append({"scene_id":scene["scene_id"], "job_sha256":job["job_sha256"],
                         "video_asset":ref, "review":review})
    return d, bindings, previous


def reviewed_bindings(direction, reviewed_prefix):
    """Return complete reviewed chapter bindings, never partial footage."""
    d, bindings, _ = _verified_prefix(direction, reviewed_prefix)
    if len(bindings) != len(d["scenes"]):
        raise ValueError("Hold: incomplete reviewed chapter")
    return bindings


def resume(direction, reviewed_prefix, destination=None, *, keyframe=None, seed=42):
    """Reuse a contiguous verified prefix; prepare at most one new shot."""
    d, bindings, previous = _verified_prefix(direction, reviewed_prefix)
    n = len(bindings)
    if n == len(d["scenes"]):
        return {"status":"chapter_ready_for_assembly_review", "reused_shots":n, "rendered":False}
    next_id = d["scenes"][n]["scene_id"]
    result = {"status":"next_shot_pending", "reused_shots":n, "next_scene_id":next_id, "rendered":False}
    if destination is not None:
        if previous is None:
            result["job"] = ltx.package(d,next_id,destination,keyframe=keyframe,seed=seed)
        else:
            if keyframe is not None:
                raise ValueError("Continuation must use verified preceding tail")
            bundle, _, ref, _ = previous
            result["job"] = ltx.package(d,next_id,destination,predecessor=bundle,
                reviewed_video=video_asset._root()/ref["file"],reviewed_sha256=ref["sha256"],seed=seed)
        result["status"] = "next_shot_prepared_not_rendered"
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("story", type=Path)
    p.add_argument("--free-seconds", type=int, required=True)
    p.add_argument("--setup-seconds", type=int, default=restore.MIN_RESTORE_SECONDS)
    a = p.parse_args()
    print(json.dumps(plan_story(worker._json(a.story), free_seconds=a.free_seconds,
                                setup_seconds=a.setup_seconds), indent=2))


if __name__ == "__main__":
    main()
