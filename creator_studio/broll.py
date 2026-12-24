"""Optional curated or provider-verified B-roll, independently checked."""
import hashlib
import json
import re
from pathlib import Path
import shutil
import subprocess

from PIL import Image

from .local_media import local_candidates
from . import commons_reference, commons, web_handoff
from .quality import scene_filter

MAX_CANDIDATES = 2
MAX_BYTES = 80 * 1024 * 1024


def _digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""):
            h.update(block)
    return h.hexdigest()


def _select(candidates, acquire, primary, target, scene, proposed, seconds, size, used, run, crop, assess, *, external=False):
    """The verified snapshot is the same file passed to the renderer."""
    frame=target.with_suffix(".png")
    attempts=0
    try:
        primary_hash=_digest(primary)
        for row in candidates:
            identity=row.get("source")
            if (row.get("kind")!="video" or not isinstance(identity,str) or not 0<len(identity)<=2048
                    or identity in used or not isinstance(row.get("photographer"),str)
                    or not row["photographer"].strip()):
                continue
            if external:
                if (row.get("provider")!="commons" or row.get("acquisition")!="commons_exact_reference"
                        or row.get("rights_review")!="provider_metadata"
                        or commons.LICENSES.get(row.get("license_url"))!=row.get("license")
                        or not row.get("license")
                        or row.get("shot_key")!=web_handoff.shot_key(scene["query"],proposed["detail_phrase"])):
                    continue
            elif row.get("license") not in ("CC0","CC-BY-4.0"):
                continue
            if attempts>=MAX_CANDIDATES:
                break
            attempts+=1
            try:
                target.unlink(missing_ok=True)
                acquire(row,target)
                if not 0<target.stat().st_size<=MAX_BYTES:
                    continue
                digest=_digest(target)
                if digest==primary_hash or (external and digest!=row.get("asset_sha256")):
                    continue
                remaining=seconds-proposed["cut_seconds"]
                formats="mov,matroska,webm,ogg" if external else "mov"
                codecs=("h264","hevc","av1","vp8","vp9","theora") if external else ("h264","hevc","av1","vp9")
                info=json.loads(run(["ffprobe","-v","error","-protocol_whitelist","file,pipe",
                    "-format_whitelist",formats,"-select_streams","v:0",
                    "-show_entries","stream=width,height,codec_name:format=duration",
                    "-of","json",str(target)],timeout=10))
                stream=info["streams"][0]
                w,h=size
                if (len(info["streams"])!=1 or stream["codec_name"] not in codecs
                    or not w<=stream["width"]<=4096 or not h<=stream["height"]<=4096
                    or not remaining+.05<=float(info["format"]["duration"])<600):
                    continue
                frames=[]
                for f in (.15,.5,.85):
                    run(["ffmpeg","-y","-v","error","-protocol_whitelist","file,pipe",
                         "-ss",f"{remaining*f:.6f}","-i",str(target),"-frames:v","1",
                         "-vf","scale=640:-2","-threads","1",str(frame)],timeout=15)
                    with Image.open(frame) as image:
                        frames.append(crop(image,w,h))
                    frame.unlink(missing_ok=True)
                evidence=assess(frames,scene["query"],proposed["detail_phrase"])
                if evidence.get("accepted") is not True:
                    continue
                credit={k:row[k] for k in ("source","photographer","license","license_url") if k in row}
                return {"asset_identity":identity,"asset_sha256":digest,
                        "asset_provider":"commons" if external else "curated_local",
                        "credit":credit,"semantic_evidence":evidence,"source_start_seconds":0.,
                        "duration_seconds":remaining,"attempts":attempts,
                        **({k:row[k] for k in ("provider_sha1","asset_bytes","shot_key","rights_review","acquisition","discovery_category") if k in row} if external else {})}
            except (OSError,ValueError,RuntimeError,KeyError,IndexError,subprocess.SubprocessError):
                continue
            finally:
                frame.unlink(missing_ok=True)
    except (OSError,ValueError,KeyError,TypeError):
        pass
    target.unlink(missing_ok=True)
    return None


def select_local(root, primary, target, scene, proposed, seconds, size, used, run, crop, assess):
    """Try at most two distinct curated videos without network acquisition."""
    try:
        candidates=local_candidates(Path(root),scene["subject"]+" "+proposed["detail_phrase"])
    except (OSError,ValueError,KeyError,TypeError):
        return None
    def acquire(row,target):
        path=Path(row["url"])
        if not 0<path.stat().st_size<=MAX_BYTES:
            raise ValueError("Local secondary source exceeds byte limit")
        shutil.copyfile(path,target)
    return _select(candidates,acquire,primary,target,scene,proposed,seconds,size,used,run,crop,assess)


def select_commons(search, primary, target, scene, proposed, seconds, size, used, run, crop, assess, *, future_shots=0):
    """Only the existing strict Commons search/download path authorizes B-roll."""
    # The camera wording is a direction, not the name of the subject.
    # Prefer remaining words from the detail clause for retrieval, and
    # bind/verify the entire spoken second clause without deleting words.
    action=re.sub(r"\b(?:close[- ]up|in detail|a closer look|fine details?|macro view)\b",
                  " ",proposed["detail_phrase"],flags=re.I).strip()
    candidates=search.discover_secondary(scene["query"],proposed["detail_phrase"],
        subject=scene["subject"],action=action or scene["action"],setting=scene["setting"],
        future_shots=future_shots,excluded_sources=used)
    return _select(candidates,commons_reference.download_verified,primary,target,scene,proposed,
                   seconds,size,used,run,crop,assess,external=True)


def edit_filter(width,height,cut_seconds,seconds):
    cut=round(cut_seconds*30)
    remaining=round(seconds*30)-cut
    vf=scene_filter(width,height,False)
    return (f"[0:v]fps=30,trim=end_frame={cut},setpts=PTS-STARTPTS,{vf}[a];"
            f"[1:v]fps=30,trim=end_frame={remaining},setpts=PTS-STARTPTS,{vf}[b];"
            "[a][b]concat=n=2:v=1:a=0,fps=30[vout]")
