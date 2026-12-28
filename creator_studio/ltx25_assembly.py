"""Native, CPU-only LTX story finishing. No TTS download, GPU, or publication.

Each reviewed 49-frame source contributes exactly the first 48 frames at 24fps.
Narration must be a hash-pinned mono WAV fitting its beat without time stretching.
A single PCM timeline is mastered once and AAC-encoded once across all cuts.
"""
import argparse
import hashlib
import json
import os
import subprocess
import tempfile
import wave
from pathlib import Path

from . import (audio_mix, generative_shot as worker, ltx25_production as production,
               narration_asset, video_asset, quality)

FPS = 24
DISPLAY_FRAMES = 48
RATE = 48000
BEAT_SAMPLES = 96000
WIDTH, HEIGHT = 1280, 720
MAX_MANIFEST = 128 * 1024


def _run(args, timeout=180):
    return subprocess.run(args, capture_output=True, check=True, timeout=timeout).stdout


def _read_json(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_MANIFEST:
        raise ValueError("Expected bounded local JSON")
    return json.loads(path.read_text(encoding="utf-8"))


def _narration_rows(scenes, narrations, root):
    if not isinstance(narrations, dict) or set(narrations) != {s["scene_id"] for s in scenes}:
        raise ValueError("Exactly one narration asset per directed beat is required")
    rows, seen = [], {}
    for i, scene in enumerate(scenes):
        sid = scene["scene_id"]
        path = root / f"voice-{i:02}.wav"
        _, evidence = narration_asset.load(narrations[sid], scene["narration"], path)
        digest = evidence["sha256"]
        if digest in seen and seen[digest] != scene["narration"]:
            raise ValueError("Same narration recording assigned to different lines")
        seen[digest] = scene["narration"]
        # Compare integer samples without floating-point rounding.
        if evidence["sample_frames"] > 2 * evidence["sample_rate"]:
            raise ValueError(f"Narration exceeds two-second beat: {sid}; rewrite or re-record before GPU")
        pcm = _run(["ffmpeg","-nostdin","-v","error","-xerror","-i",str(path),
                    "-map","0:a:0","-ac","1","-ar",str(RATE),"-c:a","pcm_s16le",
                    "-f","s16le","pipe:1"], 30)
        if not pcm or len(pcm)%2 or len(pcm)//2 > BEAT_SAMPLES:
            raise ValueError(f"Narration resample exceeds beat: {sid}")
        # Preserve speech samples. Center a short gap, but never delay by more than 50 ms.
        samples = len(pcm)//2
        leading = min(2400,(BEAT_SAMPLES-samples)//2)
        trailing = BEAT_SAMPLES-samples-leading
        path.unlink()
        rows.append((b"\0"*(2*leading)+pcm+b"\0"*(2*trailing), {
            "scene_id":sid, "narration":scene["narration"], "source_sha256":evidence["sha256"],
            "start_frame":i*DISPLAY_FRAMES, "end_frame_exclusive":(i+1)*DISPLAY_FRAMES,
            "start_sample":i*BEAT_SAMPLES, "speech_start_sample":i*BEAT_SAMPLES+leading,
            "speech_end_sample_exclusive":i*BEAT_SAMPLES+leading+samples,
            "end_sample_exclusive":(i+1)*BEAT_SAMPLES,
            "source_duration_seconds":evidence["duration_seconds"],
            "leading_silence_samples":leading, "trailing_silence_samples":trailing,
            "spoken_text_verified":False, "word_alignment_verified":False}))
    return rows


def _report(rows):
    return {"fps":FPS, "sample_rate":RATE, "shot_count":len(rows),
            "duration_seconds":2*len(rows), "narration_duration_measured":True,
            "time_stretched":False, "rows":[row for _,row in rows]}


def stage_recordings(story, recordings, *, origin="operator_supplied"):
    """Import explicit local WAVs from an already provisioned voice workflow.

    Validate all measured durations before staging; no TTS fallback or download.
    Recordings is a mapping of exact scene IDs to local WAV paths.
    """
    worker._local()
    plan=production.plan_story(story,free_seconds=0)
    scenes=[s for c in plan["chapters"] for s in c["direction"]["scenes"]]
    if not isinstance(recordings,dict) or set(recordings)!={s["scene_id"] for s in scenes}:
        raise ValueError("Exactly one recording path per directed beat is required")
    if origin not in narration_asset.ORIGINS:
        raise ValueError("Unsupported recording origin")
    snapshots={}
    seen={}
    for s in scenes:
        sid=s["scene_id"]
        path=Path(recordings[sid])
        if path.suffix.lower()!=".wav":
            raise ValueError("Expected local WAV recordings")
        data=narration_asset._read(path)
        rate,frames=narration_asset._decode(data,[])
        if frames>2*rate:
            raise ValueError(f"Narration exceeds two-second beat: {sid}; rewrite or re-record before GPU")
        digest=worker._digest(data)
        if digest in seen and seen[digest]!=s["narration"]:
            raise ValueError("Same narration recording assigned to different lines")
        seen[digest]=s["narration"]
        snapshots[sid]=data
    assets={s["scene_id"]:narration_asset.stage(snapshots[s["scene_id"]],s["narration"],origin=origin)
            for s in scenes}
    return assets, preflight(story,assets)


def preflight(story, narrations):
    """Measure every recorded line BEFORE consuming any GPU allowance."""
    worker._local()
    plan = production.plan_story(story, free_seconds=0)
    scenes = [s for chapter in plan["chapters"] for s in chapter["direction"]["scenes"]]
    with tempfile.TemporaryDirectory(prefix="ltx-narration-check-") as t:
        return _report(_narration_rows(scenes,narrations,Path(t)))


def _probe(path, count, *, audio):
    data = json.loads(_run(["ffprobe","-v","error","-count_frames","-show_streams",
                            "-of","json",str(path)],60))
    streams = data["streams"]
    videos = [s for s in streams if s["codec_type"]=="video"]
    audios = [s for s in streams if s["codec_type"]=="audio"]
    if len(videos)!=1 or len(streams)!=(2 if audio else 1) or len(audios)!=int(audio):
        raise ValueError("Unexpected streams in assembled export")
    v = videos[0]
    if (v["width"],v["height"],v["codec_name"],v["avg_frame_rate"],v["pix_fmt"]) != (WIDTH,HEIGHT,"h264","24/1","yuv420p"):
        raise ValueError("Export geometry, codec or frame rate differs from approved edit")
    if (int(v["nb_read_frames"])!=count or abs(float(v["start_time"]))>1e-6
            or abs(float(v["duration"])-count/FPS)>1e-5):
        raise ValueError("Export frame clock changed")
    # Check every actual presentation timestamp, not only the average rate.
    packets=json.loads(_run(["ffprobe","-v","error","-select_streams","v:0",
                            "-show_packets","-show_entries","packet=pts",
                            "-of","json",str(path)],60))["packets"]
    if v["time_base"]!="1/24000" or sorted(int(p["pts"]) for p in packets)!=list(range(0,count*1000,1000)):
        raise ValueError("Non-uniform presentation timestamps")
    if audio:
        a = audios[0]
        if (a["codec_name"]!="aac" or int(a["sample_rate"])!=RATE or a["channels"]!=1
                or abs(float(a["start_time"]))>1/RATE
                or abs(float(a["duration"])-count/FPS)>1/RATE):
            raise ValueError("Export narration clock changed")
    return {"frames":count,"duration_seconds":count/FPS,"width":WIDTH,"height":HEIGHT}


def _assemble(chapters, narrations, output):
    worker._local()
    output = Path(output)
    if output.suffix.lower()!=".mp4" or output.exists() or output.is_symlink():
        raise ValueError("Use a new MP4 output path")
    scenes = [s for direction,_,_ in chapters for s in direction["scenes"]]
    if not 1<=len(scenes)<=30 or len({s["scene_id"] for s in scenes})!=len(scenes):
        raise ValueError("Invalid or duplicate assembly scenes")
    with tempfile.TemporaryDirectory(prefix="ltx-native-assembly-",dir=output.parent) as t:
        root = Path(t)
        rows = _narration_rows(scenes,narrations,root)
        bindings, cuts = [], []
        for direction, reviewed, reason in chapters:
            if bindings:
                cuts.append({"frame":len(bindings)*DISPLAY_FRAMES,"reason":reason,
                             "requires_editorial_review":True})
            bindings.extend(production.reviewed_bindings(direction,reviewed))
        if len({b["video_asset"]["sha256"] for b in bindings}) != len(bindings):
            raise ValueError("Duplicate clip source across chapters")
        # Encode only the approved display crop, retaining the native temporal clock.
        names = []
        for i,(binding,(_,row)) in enumerate(zip(bindings,rows)):
            ref = binding["video_asset"]
            data = video_asset._read(video_asset._root()/ref["file"])
            if hashlib.sha256(data).hexdigest()!=ref["sha256"]:
                raise ValueError("Reviewed clip bytes changed")
            source = root/"source.mp4"
            source.write_bytes(data)
            name = f"shot-{i:02}.mp4"
            _run(["ffmpeg","-nostdin","-v","error","-xerror","-protocol_whitelist","file,pipe",
                  "-f","mov","-threads","2","-i",str(source),"-map","0:v:0","-an","-sn","-dn",
                  "-filter_threads","1","-vf","crop=1280:720:0:24,trim=end_frame=48,settb=1/24,setpts=N,setsar=1",
                  "-c:v","libx264","-threads","2","-preset","fast","-crf","17",
                  "-pix_fmt","yuv420p","-r","24","-enc_time_base","1/24","-fps_mode","cfr","-video_track_timescale","24000",
                  str(root/name)])
            source.unlink()
            _probe(root/name,DISPLAY_FRAMES,audio=False)
            names.append(name)
            row["video_sha256"] = ref["sha256"]
            row["job_sha256"] = binding["job_sha256"]
        listing=root/"concat.txt"
        listing.write_text("".join(f"file '{n}'\nduration 2.000000\n" for n in names))
        audio_path=root/"voice.wav"
        with wave.open(str(audio_path),"wb") as wav:
            wav.setparams((1,2,RATE,0,"NONE","not compressed"))
            for pcm,_ in rows:
                wav.writeframes(pcm)
        candidate=root/"candidate.mp4"
        count=len(rows)*DISPLAY_FRAMES
        # No source audio is mapped; one AAC encode, no per-clip priming gaps.
        _run(["ffmpeg","-nostdin","-v","error","-xerror","-f","concat","-safe","1",
              "-i",str(listing),"-i",str(audio_path),"-map","0:v:0","-map","1:a:0","-c:v","copy",
              "-af",f"{audio_mix.MASTER_FILTER},aresample={RATE},apad,atrim=end_sample={len(rows)*BEAT_SAMPLES},asetpts=N/SR/TB",
              "-c:a","aac","-b:a","160k","-ar",str(RATE),"-movie_timescale",str(RATE),
              "-movflags","+faststart",str(candidate)],300)
        clock = _probe(candidate,count,audio=True)
        audio = quality.inspect_audio(candidate)
        if not audio["passes"]:
            raise ValueError("Mastered narration failed measured loudness or peak gate")
        export = quality.inspect_export(candidate,WIDTH,HEIGHT)
        # Atomically publish only to a new PRIVATE local path. Never overwrite.
        digest = worker._digest(candidate.read_bytes())
        os.link(candidate,output)
    return {**_report(rows),"clock":clock,"audio":audio,"export":export,"chapter_cuts":cuts,
            "output_sha256":digest,"source_audio_reused":False,"anchor_frames_displayed":False,
            "status":"awaiting_editorial_review","published":False}


def assemble_chapter(direction, reviewed, narrations, output):
    """Private single-chapter draft for early evaluation."""
    return _assemble([(production.prepare(direction),reviewed,"opening")],narrations,output)


def assemble_story(story, reviewed_chapters, narrations, output):
    """Full planned story, with no missing scenes or cross-chapter duplicates."""
    plan=production.plan_story(story,free_seconds=0)
    if not isinstance(reviewed_chapters,list) or len(reviewed_chapters)!=len(plan["chapters"]):
        raise ValueError("Exactly one reviewed prefix per planned chapter required")
    return _assemble([(c["direction"],r,c["cut_reason"]) for c,r in
                      zip(plan["chapters"],reviewed_chapters)],narrations,output)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="action",required=True)
    stage=sub.add_parser("stage")
    stage.add_argument("story",type=Path);stage.add_argument("recordings",type=Path)
    stage.add_argument("output",type=Path)
    stage.add_argument("--origin",choices=narration_asset.ORIGINS,default="operator_supplied")
    check=sub.add_parser("preflight")
    check.add_argument("story",type=Path);check.add_argument("narrations",type=Path)
    assembly=sub.add_parser("assemble")
    assembly.add_argument("story",type=Path);assembly.add_argument("narrations",type=Path)
    assembly.add_argument("reviews",type=Path);assembly.add_argument("output",type=Path)
    a=p.parse_args()
    story=_read_json(a.story)
    if a.action=="stage":
        if a.output.exists() or a.output.is_symlink():
            p.error("Choose a new narration manifest path")
        assets,report=stage_recordings(story,_read_json(a.recordings),origin=a.origin)
        worker._write(a.output,assets)
        print(json.dumps(report,indent=2))
        return
    narrations=_read_json(a.narrations)
    if a.action=="preflight":
        report=preflight(story,narrations)
    else:
        # Each chapter contains ordered [bundle_path, receipt_path, review_object] triples.
        report=assemble_story(story,_read_json(a.reviews),narrations,a.output)
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
