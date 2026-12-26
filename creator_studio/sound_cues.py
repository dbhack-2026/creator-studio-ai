"""Local original sound effects anchored to measured scene/action timing.

Hash-pinned PCM WAVs are mixed under narration before segment encoding; visual
duration and narration/caption timing never depend on effect availability.
No remote generation, sound classification or editorial approval is implied.
"""
import hashlib
import io
import math
import os
import re
import stat
import subprocess
import tempfile
import wave
from array import array
from pathlib import Path

from .limits import cloud_mode
RATE=48000
MAX_BYTES=6*1024*1024


def _number(value,lo,hi):
    if type(value) not in (int,float) or not math.isfinite(value) or not lo<=value<=hi:
        raise ValueError("Sound cue number outside bounds")
    return float(value)


def _anchor(value,motion):
    if not isinstance(value,dict): raise ValueError("Invalid sound anchor")
    kind=value.get("kind")
    if kind=="fraction" and set(value)=={"kind","at"}:
        at=_number(value["at"],0,1);return {"kind":kind,"at":at},at
    if kind=="state_track" and set(value)=={"kind","index","edge"}:
        tracks=motion.get("state_tracks",[])
        i=value["index"];edge=value["edge"]
        if type(i) is not int or not 0<=i<len(tracks) or edge not in ("start","end"):
            raise ValueError("Unknown sound state-track anchor")
        return dict(value),tracks[i][edge]
    if kind=="joint_key" and set(value)=={"kind","part","key"}:
        p=next((p for p in motion.get("articulated_rig",[]) if p["id"]==value["part"]),None)
        i=value["key"]
        if not p or type(i) is not int or not 0<=i<len(p["angles"]):
            raise ValueError("Unknown sound joint-key anchor")
        return dict(value),p["angles"][i]["at"]
    raise ValueError("Unsupported sound anchor")


def validate_cues(cues,motion=None):
    if cloud_mode(): raise ValueError("Original sound handoff is local-only")
    if not isinstance(cues,list) or not 1<=len(cues)<=4: raise ValueError("Expected 1–4 sound cues")
    result=[]
    for cue in cues:
        if not isinstance(cue,dict) or set(cue)!={"asset","start","end","peak_db"}:
            raise ValueError("Invalid sound cue fields")
        a=cue["asset"]
        if (not isinstance(a,dict) or set(a)!={"file","sha256","origin"} or
            not isinstance(a["file"],str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}\.wav",a["file"]) or
            not isinstance(a["sha256"],str) or not re.fullmatch(r"[0-9a-f]{64}",a["sha256"]) or
            a["origin"] not in ("chatgpt_generated","operator_original")):
            raise ValueError("Sound requires an original, hash-pinned WAV basename")
        start,s=_anchor(cue["start"],motion or {});end,e=_anchor(cue["end"],motion or {})
        if e-s<.02-1e-9: raise ValueError("Sound cue must have a positive bounded interval")
        result.append({"asset":dict(a),"start":start,"end":end,"peak_db":_number(cue["peak_db"],-36,-12)})
    return result


def _load(ref,target):
    root=os.getenv("CREATOR_SOUND_ROOT")
    if not root: raise ValueError("Set CREATOR_SOUND_ROOT for staged original sounds")
    p=Path(root).resolve()/ref["file"]
    try:
        fd=os.open(p,os.O_RDONLY|os.O_NONBLOCK|getattr(os,"O_NOFOLLOW",0))
        with os.fdopen(fd,"rb") as stream:
            if p.is_symlink() or not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError("Sound asset must be a regular non-symlink WAV")
            data=stream.read(MAX_BYTES+1)
    except OSError as exc: raise ValueError("Cannot open sound asset") from exc
    if len(data)>MAX_BYTES or hashlib.sha256(data).hexdigest()!=ref["sha256"]:
        raise ValueError("Sound asset size or SHA-256 mismatch")
    try:
        with wave.open(io.BytesIO(data),"rb") as f:
            rate,n,channels=f.getframerate(),f.getnframes(),f.getnchannels()
            if f.getsampwidth()!=2 or f.getcomptype()!="NONE" or channels not in (1,2) or not 16000<=rate<=48000 or not .1<=n/rate<=30:
                raise ValueError("Sound requires .1–30 seconds PCM16 mono/stereo WAV")
            pcm=f.readframes(n)
            if len(pcm)!=n*channels*2: raise ValueError("Truncated sound PCM")
            samples=array("h");samples.frombytes(pcm)
            if __import__("sys").byteorder!="little":samples.byteswap()
            peak=max(abs(v) for v in samples)
            if peak<8: raise ValueError("Sound source too quiet or silent")
    except (wave.Error,EOFError) as exc: raise ValueError("Invalid sound WAV") from exc
    target.write_bytes(data)
    return n/rate,20*math.log10(peak/32768)


def _resolve(anchor,seconds,receipt):
    kind=anchor["kind"]
    if kind=="fraction":return anchor["at"]*seconds
    if not receipt: raise ValueError("Motion receipt required for action sound anchor")
    if kind=="state_track":
        try:return receipt["state_tracks"][anchor["index"]][anchor["edge"]+"_seconds"]
        except (KeyError,IndexError,TypeError) as exc:raise ValueError("Missing rendered state-track timing") from exc
    if kind=="joint_key":
        try:
            p=next(p for p in receipt["articulated_joints"] if p["id"]==anchor["part"])
            return p["angles"][anchor["key"]]["at"]*(receipt["rendered_frames"]-1)/receipt["native_fps"]
        except (KeyError,IndexError,StopIteration,TypeError,ZeroDivisionError) as exc:raise ValueError("Missing rendered joint-key timing") from exc
    raise ValueError("Unknown rendered sound anchor")


def mix(voice,output,cues,seconds,*,motion=None,receipt=None):
    """Pad/trim to the measured scene clock and mix one-shot effects with ducking.

    A short sound ends naturally rather than looping/stretching. A long sound
    is trimmed to its authored interval. Never modify the input narration.
    """
    cues=validate_cues(cues,motion)
    if not .1<=_number(seconds,.1,30)<=30:raise ValueError("Sound scene duration outside bounds")
    total=round(seconds*RATE)
    output=Path(output);voice=Path(voice)
    if output.resolve()==voice.resolve():raise ValueError("Sound mix requires a new output")
    with tempfile.TemporaryDirectory(prefix="scene-sound-",dir=output.parent) as d:
        root=Path(d);inputs=[];filters=[];rows=[]
        for i,c in enumerate(cues,1):
            start=round(_resolve(c["start"],seconds,receipt)*RATE)
            end=round(_resolve(c["end"],seconds,receipt)*RATE)
            if not 0<=start<end<=total:raise ValueError("Sound cue outside measured scene")
            target=root/f"sound-{i}.wav";duration,source_peak=_load(c["asset"],target)
            n=min(end-start,round(duration*RATE))
            if n<round(.02*RATE):raise ValueError("Sound cue too short after fitting")
            gain=max(-60,min(36,c["peak_db"]-source_peak))
            fade=min(round(.045*RATE),n//4)
            inputs.extend(["-i",str(target)])
            filters.append(f"[{i}:a]aformat=sample_rates={RATE}:channel_layouts=mono,atrim=end_sample={n},asetpts=N/SR/TB,volume={gain:.4f}dB,afade=t=in:ss=0:ns={fade},afade=t=out:ss={n-fade}:ns={fade},adelay={start}S:all=1,apad,atrim=end_sample={total}[s{i}]")
            rows.append({"asset_sha256":c["asset"]["sha256"],"origin":c["asset"]["origin"],"start_anchor":c["start"],"end_anchor":c["end"],
                         "start_samples":start,"end_samples":start+n,"requested_end_samples":end,"source_seconds":duration,
                         "source_peak_dbfs":round(source_peak,3),"gain_db":round(gain,3),"looped":False})
        joins="".join(f"[s{i}]" for i in range(1,len(cues)+1))
        # Voice is the duration master. Sidechain reduces effects under speech.
        filters += [f"[0:a]aformat=sample_rates={RATE}:channel_layouts=mono,apad,atrim=end_sample={total},asetpts=N/SR/TB,asplit=2[voice][key]",
                    f"{joins}amix=inputs={len(cues)}:duration=first:normalize=0[fx]",
                    "[fx][key]sidechaincompress=threshold=0.035:ratio=4:attack=12:release=200[duck]",
                    f"[voice][duck]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95:level=0:latency=1,apad,atrim=end_sample={total}[out]"]
        candidate=root/"mix.wav"
        subprocess.run(["ffmpeg","-v","error","-y","-i",str(voice),*inputs,"-filter_complex",";".join(filters),"-map","[out]","-c:a","pcm_s16le",str(candidate)],check=True,capture_output=True,timeout=90)
        with wave.open(str(candidate)) as f:
            if f.getframerate()!=RATE or f.getnchannels()!=1 or f.getnframes()!=total:
                raise RuntimeError("Sound mix changed measured scene clock")
        candidate.replace(output)
    return {"method":"anchored_original_sound_v1","sample_rate":RATE,"scene_samples":total,"cue_count":len(rows),"cues":rows,
            "ducking":"voice_sidechain","narration_clock_preserved":True,"editorial_audio_verified":False}
