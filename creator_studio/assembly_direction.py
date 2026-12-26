"""Conservative, caption-safe chapter transitions for local review previews."""
import math
import re
from pathlib import Path

from .limits import cloud_mode
from .quality import caption_filter

CHAPTER_DIP = "chapter_dip_v1"
FRAME_LOCKED = "frame_locked_v1"
# Explicit changes of subject only; ordinary "next"/"then" are not chapter breaks.
CHAPTER_CUE = re.compile(r"^(?:turning to\b|now let['’]s (?:turn to|look at)\b|"
                         r"on a different topic\b|moving on to\b)", re.I)
HALF_SECONDS = .20
MAX_DIPS = 5


def validate_style(value):
    if value is None:
        return None
    if not isinstance(value,str) or value not in (CHAPTER_DIP, FRAME_LOCKED):
        raise ValueError("Unsupported assembly style")
    if cloud_mode():
        raise ValueError("Chapter transitions are local-only")
    return value


def plan_boundaries(scenes, records):
    """Use explicit section-change cues; preserve hard cuts everywhere else."""
    if len(scenes) != len(records):
        raise ValueError("Transition timeline mismatch")
    rows = []
    used = 0
    for i, (scene, current) in enumerate(zip(scenes, records)):
        if not i:
            continue
        previous = records[i-1]
        at = current["start_seconds"]
        if not math.isfinite(at) or at <= 0:
            raise ValueError("Invalid transition timeline")
        method, reason = "cut", "continuity_cut"
        if CHAPTER_CUE.match(scene["narration"]):
            if min(previous["duration_seconds"], current["duration_seconds"]) < 2:
                reason = "clip_too_short"
            elif used >= MAX_DIPS:
                reason = "transition_budget"
            else:
                method, reason = "dip", "explicit_section_change_cue"
                used += 1
        rows.append({"from_scene": previous["scene_id"], "to_scene": current["scene_id"],
                     "at_seconds": at, "method": method, "reason": reason,
                     "half_seconds": HALF_SECONDS if method == "dip" else 0.})
    return rows


def _audio_hash(path, run):
    return run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a:0",
                "-c:a", "copy", "-f", "hash", "-hash", "sha256", "-"]).strip()


def _audio_clock(path, run):
    # Compare packet times as well as payloads. Copying bytes alone is not
    # sufficient evidence that narration still starts at the right time.
    return run(["ffprobe","-v","error","-select_streams","a:0","-show_packets",
                "-show_entries","packet=pts_time,dts_time,duration_time",
                "-of","csv=p=0",str(path)],timeout=90)


def render_preview(out: Path, selected, rows, video_name, w, h, run, theme=None):
    """Re-encode clean visuals only, then burn the unchanged combined SRT.
    Keep the baseline encoded narration stream and frame count.
    """
    from .audio_mix import video_stream_timing
    from .quality import inspect_export
    dips = [r for r in rows if r["method"] == "dip"]
    if not dips:
        return "hard_cuts", False
    if any(not record.get("clean_video_sha256") for _, record in selected):
        for row in dips:
            row.update(method="cut", reason="legacy_clip_missing_clean_plate", half_seconds=0.)
        return "legacy_clean_plate_missing", False
    names = []
    for i, (folder, record) in enumerate(selected):
        name = f"clean-{i:02}.mp4"
        # FFmpeg versions differ in whether the caption encode emits a
        # final duplicate frame. Match each reviewed clip's actual count
        # rather than manufacturing extra frames at the end of the film.
        clean, reviewed = folder/"clean.mp4", folder/"final.mp4"
        source_clock, target_clock = video_stream_timing(clean), video_stream_timing(reviewed)
        delta = target_clock["frames"] - source_clock["frames"]
        if abs(delta) > 2:
            raise RuntimeError("Clean plate frame count differs from reviewed clip by more than two frames")
        if delta:
            # Only a bounded tail adjustment; source clips remain untouched.
            vf = (f"tpad=stop_mode=clone:stop={max(0,delta)},"
                  f"trim=end_frame={target_clock['frames']},setpts=N/(30*TB)")
            run(["ffmpeg","-v","error","-filter_threads","1","-i",str(clean),
                 "-vf",vf,"-an","-c:v","libx264","-threads","2","-preset","veryfast",
                 "-crf","23","-fps_mode","passthrough",str(out/name)],timeout=240)
            if video_stream_timing(out/name)["frames"] != target_clock["frames"]:
                raise RuntimeError("Clean plate frame reconciliation failed")
        else:
            # Hard-link only the previously hash-verified immutable clean plate.
            (out/name).hardlink_to(clean)
        record["clean_plate_frame_adjustment"] = delta
        names.append(name)
    (out/"clean-concat.txt").write_text("".join(
        f"file '{name}'\nduration {record['duration_seconds']:.6f}\n"
        for name, (_,record) in zip(names,selected)), encoding="utf-8")
    filters = []
    for row in dips:
        at = row["at_seconds"]
        start, end = at-HALF_SECONDS, at+HALF_SECONDS
        # Timeline-enable each fade half, so it cannot black out other scenes.
        filters += [f"fade=t=out:st={start:.6f}:d={HALF_SECONDS}:enable='gte(t,{start:.6f})*lt(t,{at:.6f})'",
                    f"fade=t=in:st={at:.6f}:d={HALF_SECONDS}:enable='between(t,{at:.6f},{end:.6f})'"]
    filters.append(caption_filter(h>w,theme=theme))
    baseline = out/video_name
    candidate = out/"transitioned.mp4"
    before = inspect_export(baseline,w,h)
    clock = video_stream_timing(baseline)
    # The AAC-bearing stream-copy baseline can start a frame or two
    # after zero; retain that offset rather than shifting visual cues.
    filters.insert(0,f"setpts=PTS+{clock['start_seconds']:.6f}/TB")
    run(["ffmpeg","-v","error","-filter_threads","1","-f","concat","-safe","1","-i","clean-concat.txt",
         "-i", video_name,"-map","0:v:0","-map","1:a:0","-vf",",".join(filters),
         "-fps_mode","passthrough","-c:v","libx264","-threads","2","-preset","veryfast","-crf","22",
         "-c:a","copy","-movflags","+faststart",candidate.name],cwd=out,timeout=600)
    after = inspect_export(candidate,w,h)
    new_clock = video_stream_timing(candidate)
    audio_matches = (_audio_hash(baseline,run) == _audio_hash(candidate,run)
                     and _audio_clock(baseline,run) == _audio_clock(candidate,run))
    if (not audio_matches
            or new_clock["frames"] != clock["frames"]
            or abs(new_clock["start_seconds"]-clock["start_seconds"]) > .04
            or abs(new_clock["duration_seconds"]-clock["duration_seconds"]) > .04
            or abs(after["duration"]-before["duration"]) > .04):
        raise RuntimeError(f"Transition assembly changed audio or video timing: {clock} vs {new_clock}; duration {before['duration']} vs {after['duration']}; audio match {audio_matches}")
    candidate.replace(baseline)
    for name in names+["clean-concat.txt"]:
        (out/name).unlink()
    return "chapter_dips_rendered", True
