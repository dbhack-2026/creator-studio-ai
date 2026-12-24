"""Optional local-curated B-roll: independently verified secondary moving footage."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

from PIL import Image

from .local_media import local_candidates
from .quality import scene_filter

MAX_CANDIDATES = 2
MAX_BYTES = 80 * 1024 * 1024


def _digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""):
            h.update(block)
    return h.hexdigest()


def select_local(root, primary, target, scene, proposed, seconds, size, used, run, crop, assess):
    """Try at most two distinct curated videos. No additional network acquisition.

    The snapshot that is verified is the same file passed to the renderer.
    Candidates that fail any gate never earn a credit or reserve an identity.
    """
    frame=target.with_suffix(".png")
    attempts=0
    try:
        candidates=local_candidates(Path(root),scene["subject"]+" "+proposed["detail_phrase"])
        primary_hash=_digest(primary)
        for row in candidates:
            identity=row.get("source")
            if (row.get("kind")!="video" or row.get("license") not in ("CC0","CC-BY-4.0")
                    or not isinstance(identity,str) or not 0<len(identity)<=2048 or identity in used
                    or not isinstance(row.get("photographer"),str) or not row["photographer"].strip()):
                continue
            if attempts>=MAX_CANDIDATES:
                break
            attempts+=1
            try:
                path=Path(row["url"])
                if not 0<path.stat().st_size<=MAX_BYTES:
                    continue
                shutil.copyfile(path,target)
                digest=_digest(target)
                if digest==primary_hash:
                    continue
                remaining=seconds-proposed["cut_seconds"]
                info=json.loads(run(["ffprobe","-v","error","-protocol_whitelist","file,pipe",
                    "-format_whitelist","mov","-select_streams","v:0",
                    "-show_entries","stream=width,height,codec_name:format=duration",
                    "-of","json",str(target)],timeout=10))
                stream=info["streams"][0]
                w,h=size
                if (len(info["streams"])!=1 or stream["codec_name"] not in ("h264","hevc","av1","vp9")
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
                return {"asset_identity":identity,"asset_sha256":digest,"asset_provider":"curated_local",
                        "credit":credit,"semantic_evidence":evidence,"source_start_seconds":0.,
                        "duration_seconds":remaining,"attempts":attempts}
            except (OSError,ValueError,RuntimeError,KeyError,IndexError,subprocess.SubprocessError):
                continue
            finally:
                frame.unlink(missing_ok=True)
    except (OSError,ValueError,KeyError,TypeError):
        pass
    target.unlink(missing_ok=True)
    return None


def edit_filter(width,height,cut_seconds,seconds):
    cut=round(cut_seconds*30)
    remaining=round(seconds*30)-cut
    vf=scene_filter(width,height,False)
    return (f"[0:v]fps=30,trim=end_frame={cut},setpts=PTS-STARTPTS,{vf}[a];"
            f"[1:v]fps=30,trim=end_frame={remaining},setpts=PTS-STARTPTS,{vf}[b];"
            "[a][b]concat=n=2:v=1:a=0,fps=30[vout]")
