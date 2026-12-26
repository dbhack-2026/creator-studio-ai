"""Frame-locked local assembly: one video frame clock and one PCM audio clock.

Source clips are immutable. Decode and normalize each clip sequentially to
bound resource use, concatenate video without inter-clip packet padding, and
encode audio once. Never overlap or time-stretch narration.
"""
import json
import math
import subprocess
import tempfile
import wave
from fractions import Fraction
from pathlib import Path

FPS = 30
RATE = 48000
SAMPLES_PER_FRAME = RATE // FPS
MAX_TAIL_SAMPLES = 4800  # 100 ms: only near-silent surplus can be removed
MAX_FRAMES = 17970
EDGE_SAMPLES = 240  # five-millisecond de-click at each internal seam


def _run(args, timeout=180):
    return subprocess.run(args, check=True, capture_output=True, timeout=timeout).stdout


def _probe(path):
    data = json.loads(_run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)], 30))
    v = next((s for s in data["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    if not v:
        raise ValueError("Missing clip video stream")
    try:
        frames = int(v["nb_frames"])
        rate = Fraction(v["r_frame_rate"])
        duration = int(v["duration_ts"]) * Fraction(v["time_base"])
    except (KeyError, ValueError, ZeroDivisionError) as exc:
        raise ValueError("Clip clock is unavailable") from exc
    if rate != FPS or not 0 < frames <= MAX_FRAMES or abs(duration - Fraction(frames, FPS)) > Fraction(1, 10):
        raise ValueError("Clip is not a bounded 30 fps source")
    return v, a, frames


def _source_clock(path):
    v, a, frames = _probe(path)
    if not a:
        raise ValueError("Missing clip narration")
    try:
        video_start = int(v["start_pts"])*Fraction(v["time_base"])
        audio_start = int(a["start_pts"])*Fraction(a["time_base"])
        audio_samples = round(int(a["duration_ts"])*Fraction(a["time_base"])*RATE)
    except (KeyError, ValueError, ZeroDivisionError) as exc:
        raise ValueError("Source audio clock is unavailable") from exc
    offset = video_start - audio_start
    if abs(offset) > Fraction(1,10):
        raise ValueError("Clip start offset exceeds bounded reconciliation")
    # The old AAC-bearing clip may begin audio one or two frames before the
    # first picture. Preserve that authored time instead of clipping speech.
    # A leading clone replaces the missing picture, not any real motion.
    leading_frames = max(0,round(offset*FPS))
    silence_samples = max(0,round(-offset*RATE))
    if audio_samples <= 0 or abs(audio_samples+silence_samples-(frames+leading_frames)*SAMPLES_PER_FRAME)>MAX_TAIL_SAMPLES:
        raise ValueError("Source audio duration differs from frame clock by more than 100 ms")
    return {"source_frames":frames,"leading_hold_frames":leading_frames,
            "leading_silence_samples":silence_samples,"source_audio_samples":audio_samples,
            "frames":frames+leading_frames}


def measure(path):
    """Return frame budget including any bounded source start reconciliation."""
    return _source_clock(path)["frames"]


def _decode_pcm(path, clock):
    pcm = _run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(path),
                 "-map", "0:a:0", "-af", f"aresample={RATE},atrim=end_sample={clock['source_audio_samples']}",
                 "-ac", "1", "-ar", str(RATE), "-c:a", "pcm_s16le",
                 "-f", "s16le", "pipe:1"])
    return b"\0\0"*clock["leading_silence_samples"] + pcm


def _fit_pcm(pcm, target, fade_in, fade_out):
    from array import array
    import sys
    if len(pcm) % 2:
        raise ValueError("Incomplete decoded PCM sample")
    samples = array("h")
    samples.frombytes(pcm)
    if sys.byteorder != "little":
        samples.byteswap()
    source = len(samples)
    diff = source - target
    if abs(diff) > MAX_TAIL_SAMPLES:
        raise ValueError("Audio differs from frame clock by more than 100 ms")
    if diff > 0:
        tail = samples[target:]
        rms = math.sqrt(sum(x*x for x in tail)/len(tail))
        # Never remove audible speech/action just to pass the frame gate.
        if rms > 32768 * 10 ** (-40/20) or max(abs(x) for x in tail) > 32768 * 10 ** (-24/20):
            raise ValueError(f"Audio extends audibly beyond the reviewed frame clock ({diff} samples, RMS {rms:.1f})")
        del samples[target:]
    elif diff < 0:
        samples.extend([0] * -diff)
    n = min(EDGE_SAMPLES, target//2)
    for i in range(n):
        if fade_in:
            samples[i] = round(samples[i]*i/n)
        if fade_out:
            samples[-i-1] = round(samples[-i-1]*i/n)
    if sys.byteorder != "little":
        samples.byteswap()
    return samples.tobytes(), {"decoded_samples":source,"retained_samples":target,
        "padded_samples":max(0,-diff),"trimmed_quiet_tail_samples":max(0,diff),
        "declick_in_samples":n if fade_in else 0,"declick_out_samples":n if fade_out else 0}


def _check_clock(path, frames, width, height):
    v,a,actual = _probe(path)
    if not a or actual != frames or (v["width"],v["height"]) != (width,height):
        raise RuntimeError("Assembled video dimensions or frame count changed")
    duration = Fraction(frames,FPS)
    if (int(v["duration_ts"])*Fraction(v["time_base"]) != duration or
        int(a["duration_ts"])*Fraction(a["time_base"]) != duration or
        int(a["sample_rate"]) != RATE or int(v["start_pts"]) != 0 or int(a["start_pts"]) != 0):
        raise RuntimeError(f"Assembled audio/video clocks disagree: video {v.get('duration_ts')} @ {v.get('time_base')}, audio {a.get('duration_ts')} @ {a.get('time_base')}, expected {duration}, starts {v.get('start_pts')}/{a.get('start_pts')}")
    packets = json.loads(_run(["ffprobe","-v","error","-select_streams","v:0","-show_packets",
        "-show_entries","packet=pts","-of","json",str(path)], 90))["packets"]
    pts = sorted(int(p["pts"]) for p in packets)
    tick = Fraction(v["time_base"])
    if len(pts) != frames or any(p*tick != Fraction(i,FPS) for i,p in enumerate(pts)):
        raise RuntimeError("Assembled video packet clock has gaps or duplicates")
    return {"frames":frames,"fps":FPS,"audio_samples":frames*SAMPLES_PER_FRAME,
            "sample_rate":RATE,"duration_seconds":float(duration),"video_packet_clock_verified":True}


def assemble(paths, output, width, height, expected_frames=None):
    """Build a new review draft; only commit after clock and loudness checks."""
    from .quality import inspect_audio, inspect_export
    paths = [Path(p) for p in paths]
    output = Path(output)
    if not 1 <= len(paths) <= 30 or output.exists():
        raise ValueError("Expected 1–30 clips and a new output file")
    clocks = [_source_clock(p) for p in paths]
    counts = [c["frames"] for c in clocks]
    total = sum(counts)
    if total > MAX_FRAMES or (expected_frames is not None and list(expected_frames) != counts):
        raise ValueError("Frame budget or selected clip clock changed")
    target = total*SAMPLES_PER_FRAME
    rows=[]
    with tempfile.TemporaryDirectory(prefix="locked-assembly-", dir=output.parent) as temp:
        root = Path(temp)
        names=[]
        with wave.open(str(root/"narration.wav"),"wb") as wav:
            wav.setparams((1,2,RATE,0,"NONE","not compressed"))
            for i,(path,count,source_clock) in enumerate(zip(paths,counts,clocks)):
                name=f"visual-{i:02}.mp4"
                _run(["ffmpeg","-nostdin","-v","error","-xerror","-threads","2","-i",str(path),
                    "-map","0:v:0","-an","-filter_threads","1","-vf",
                    f"setpts=N/(30*TB),tpad=start_mode=clone:start={source_clock['leading_hold_frames']},setpts=N/(30*TB),setsar=1",
                    "-c:v","libx264","-threads","2","-preset","veryfast","-crf","20",
                    "-pix_fmt","yuv420p","-fps_mode","passthrough","-video_track_timescale","15360",str(root/name)],600)
                v,_,actual = _probe(root/name)
                if actual!=count or (v["width"],v["height"])!=(width,height):
                    raise RuntimeError("Normalized clip dimensions or frame count changed")
                pcm, evidence = _fit_pcm(_decode_pcm(path,source_clock),count*SAMPLES_PER_FRAME,i>0,i<len(paths)-1)
                wav.writeframes(pcm)
                rows.append({"index":i,"start_frame":sum(counts[:i]),"frames":count,**source_clock,**evidence})
                names.append(name)
        listing=root/"concat.txt"
        listing.write_text("".join(f"file '{n}'\nduration {c/FPS:.6f}\n" for n,c in zip(names,counts)))
        candidate=root/"candidate.mp4"
        def encode(dest, master=False):
            args=["ffmpeg","-nostdin","-v","error","-xerror","-f","concat","-safe","1","-i",str(listing),
                "-i",str(root/"narration.wav"),"-map","0:v:0","-map","1:a:0","-c:v","copy"]
            if master:
                from .audio_mix import MASTER_FILTER
                args.extend(["-af",f"{MASTER_FILTER},aresample={RATE},apad,atrim=end_sample={target},asetpts=N/SR/TB"])
            args.extend(["-c:a","aac","-b:a","160k","-ar",str(RATE),"-movie_timescale",str(RATE),"-movflags","+faststart",str(dest)])
            _run(args,600)
        encode(candidate)
        clock=_check_clock(candidate,total,width,height)
        before=inspect_audio(candidate)
        after=before
        if not before["passes"]:
            corrected=root/"mastered.mp4"
            encode(corrected,True)
            _check_clock(corrected,total,width,height)
            measured=inspect_audio(corrected)
            if measured["passes"]:
                candidate=corrected
                after=measured
        inspect_export(candidate,width,height)
        candidate.replace(output)
    return {"method":"frame_locked_v1","clock":clock,"clips":rows,"audio_before":before,
            "audio_after":after,"mastering_applied":after is not before,
            "requires_editorial_review":True,"narration_time_stretched":False}
