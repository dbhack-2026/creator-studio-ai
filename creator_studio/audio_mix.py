"""Local-only narration mastering and continuous soundtrack finishing."""
from pathlib import Path
import json

# Reserve codec headroom; measured post-encode acceptance is unchanged.
MASTER_FILTER = "loudnorm=I=-16:TP=-3:LRA=11"

def music_config(root):
    root = Path(root).resolve()
    meta = json.loads((root/"music.json").read_text(encoding="utf-8"))
    path = (root/meta["file"]).resolve()
    if not path.is_relative_to(root) or path.suffix.lower() not in {".wav",".mp3",".flac"} or not path.is_file() or path.stat().st_size > 30*1024*1024:
        raise ValueError("Invalid music file")
    if meta.get("license") not in {"original","CC0","CC-BY-4.0"} or not meta.get("source") or not meta.get("photographer"):
        raise ValueError("Music attribution required")
    return path, {k:meta[k] for k in ("license","source","photographer")}

def mix_filter(seconds, *, continuous_clock=False):
    fade = min(1.0, seconds/3)
    # Clip AAC priming can create overlapping PTS at stream-copy joins.
    # Preserve the timeline using resampling, then emit a monotonic sample clock.
    clock = ",aresample=48000:async=1:first_pts=0,asetpts=N/SR/TB" if continuous_clock else ""
    return (f"[0:a]aformat=sample_rates=48000:channel_layouts=mono{clock},asplit=2[voice][key];"
            "[1:a]aformat=sample_rates=48000:channel_layouts=mono,volume=0.16,"
            f"atrim=duration={seconds:.3f},afade=t=in:d={fade:.3f},afade=t=out:st={seconds-fade:.3f}:d={fade:.3f}[bed];"
            "[bed][key]sidechaincompress=threshold=0.025:ratio=6:attack=20:release=350[duck];"
            f"[voice][duck]amix=inputs=2:duration=first:normalize=0,{MASTER_FILTER}[out]")


def video_stream_sha256(path):
    """Hash encoded video payloads without decoding or re-encoding them."""
    import subprocess
    result = subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(path),
                             "-map","0:v:0","-c","copy","-f","hash","-hash","sha256","-"],
                            check=True,capture_output=True,text=True,timeout=90)
    value=result.stdout.strip()
    if not value.startswith("SHA256=") or len(value)!=71:
        raise RuntimeError("Video payload hash unavailable")
    return value.split("=",1)[1]


def video_stream_timing(path):
    """Measure the encoded video's stream clock and frame count."""
    import math
    import subprocess
    result=subprocess.run(["ffprobe","-v","error","-select_streams","v:0",
                           "-show_entries","stream=start_time,duration,nb_frames",
                           "-of","json",str(path)],check=True,capture_output=True,
                          text=True,timeout=30)
    stream=json.loads(result.stdout)["streams"][0]
    timing={"start_seconds":float(stream["start_time"]),
            "duration_seconds":float(stream["duration"]),"frames":int(stream["nb_frames"])}
    if not all(math.isfinite(v) for v in timing.values()) or timing["frames"]<=0:
        raise RuntimeError("Video timing unavailable")
    return timing



def finish_original_score(path, width, height):
    """Mix a continuous local generated bed under an already assembled film.

    Replace the assembled draft only after independent audio, duration and
    encoded video checks. Temporary music and alternate files are discarded.
    """
    import hashlib
    import math
    import subprocess
    import tempfile
    from .original_score import generate
    from .quality import inspect_export, inspect_audio, master_export_audio

    path=Path(path)
    original=inspect_export(path,width,height)
    seconds=original["duration"]
    video_hash=video_stream_sha256(path)
    timing_before=video_stream_timing(path)
    before=inspect_audio(path)
    with tempfile.TemporaryDirectory(prefix="assembly-score-",dir=path.parent) as tmp:
        root=Path(tmp)
        source_seconds=min(60,max(1,math.ceil(seconds)))
        generate(root,source_seconds)
        music,credit=music_config(root)
        score_hash=hashlib.sha256(music.read_bytes()).hexdigest()
        candidate=root/"finished.mp4"
        subprocess.run(["ffmpeg","-y","-v","error","-xerror","-i",str(path),
                        "-stream_loop","-1","-i",str(music),"-filter_complex",mix_filter(seconds,continuous_clock=True),
                        "-map","0:v:0","-map","[out]","-c:v","copy","-c:a","aac","-ar","48000",
                        "-movflags","+faststart",str(candidate)],
                       check=True,capture_output=True,text=True,timeout=180)
        mastering=master_export_audio(candidate,width,height)
        after=inspect_export(candidate,width,height)
        if abs(after["duration"]-seconds)>.10:
            raise RuntimeError("Scored assembly changed duration")
        if video_stream_sha256(candidate)!=video_hash:
            raise RuntimeError("Scored assembly changed encoded video payload")
        timing_after=video_stream_timing(candidate)
        if timing_after["frames"]!=timing_before["frames"] or any(
            abs(timing_after[field]-timing_before[field])>1/30
            for field in ("start_seconds","duration_seconds")):
            raise RuntimeError("Scored assembly changed video stream timing")
        if not mastering["after"]["passes"]:
            raise RuntimeError("Scored assembly did not pass audio mastering")
        candidate.replace(path)
    return {"method":"continuous_original_score_v1","music_credit":{**credit,"kind":"music"},
            "score_sha256":score_hash,"score_source_seconds":source_seconds,
            "looped":seconds>source_seconds,"ducking":"voice_sidechain",
            "video_stream_sha256":video_hash,"video_stream_preserved":True,
            "video_timing_before":timing_before,"video_timing_after":timing_after,
            "audio_before":before,"audio_after":mastering["after"],"mastering":mastering,
            "editorial_audio_verified":False}
