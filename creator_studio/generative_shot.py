"""Operator-controlled image-to-video jobs; no provider API, paid compute or publishing."""
import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import ImageOps
from .limits import cloud_mode
from .scene_direction import prepare
from . import visual_asset, video_asset

MODEL = "ltxv-2b-0.9.8-distilled"
CONFIG = f"configs/{MODEL}.yaml"
FPS = 24
MAX_JSON = 32 * 1024
FIELDS = {"version","scene_id","direction_sha256","prompt","seconds","width",
          "height","fps","frames","seed","keyframe_sha256","target_model"}
HEX = re.compile(r"[0-9a-f]{64}")


def _local():
    if cloud_mode():
        raise ValueError("Generative GPU jobs are operator-local only")


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",",":")).encode()


def _write(path, obj):
    with path.open("x",encoding="utf-8") as f:
        json.dump(obj,f,indent=2,ensure_ascii=False)


def _json(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_JSON:
        raise ValueError("Invalid job JSON")
    return json.loads(path.read_text(encoding="utf-8"))


def _frames(seconds):
    return math.ceil(seconds*FPS/8)*8+1


def package(direction, scene_id, keyframe, destination, seed=42):
    """One reviewed still and one motion-required scene, bound to immutable inputs."""
    _local()
    d=prepare(direction)
    scene=next((s for s in d["scenes"] if s["scene_id"]==scene_id),None)
    if scene is None or not scene.get("motion_required"):
        raise ValueError("Select a motion-required directed scene")
    seconds=scene["seconds"]
    if not 2<=seconds<=8:
        raise ValueError("GPU candidate supports 2–8 second shots; split longer scenes")
    if type(seed) is not int or not 0<=seed<2**31:
        raise ValueError("Invalid seed")
    size=(720,1280) if d["format"]=="vertical" else (1280,720)
    im,_=visual_asset._decode(visual_asset._read(Path(keyframe)))
    if min(im.width/size[0],im.height/size[1])<1:
        raise ValueError("Use a reviewed keyframe large enough for the native 720p crop")
    prompt=(f"{scene['subject']} {scene['action']} in {scene['setting']}. "
            f"{scene['motion_intent']} {scene['visual_beat']} "
            f"Continuity: {d['style']}. One coherent cinematic shot; natural movement, "
            "stable identity, physically plausible contact, consistent lighting, crisp detail. No text or logos.")
    dest=Path(destination)
    dest.mkdir(mode=0o700,exist_ok=False)
    try:
        ImageOps.fit(im,size).save(dest/"keyframe.png")
        data=visual_asset._read(dest/"keyframe.png")
        job={"version":1,"scene_id":scene_id,"direction_sha256":_digest(_canonical(d)),
             "prompt":prompt,"seconds":seconds,"width":size[0],"height":size[1],"fps":FPS,
             "frames":_frames(seconds),"seed":seed,"keyframe_sha256":_digest(data),"target_model":MODEL}
        job["job_sha256"]=_digest(_canonical(job))
        _write(dest/"job.json",job)
        load_job(dest)
    except BaseException:
        shutil.rmtree(dest)
        raise
    return job


def load_job(bundle):
    _local()
    bundle=Path(bundle)
    if bundle.is_symlink() or not bundle.is_dir():
        raise ValueError("Expected a local job directory")
    job=_json(bundle/"job.json")
    if not isinstance(job,dict) or set(job)!=FIELDS|{"job_sha256"}:
        raise ValueError("Invalid job fields")
    base={k:v for k,v in job.items() if k!="job_sha256"}
    if job["job_sha256"]!=_digest(_canonical(base)):
        raise ValueError("Job digest mismatch")
    if (type(job["version"]) is not int or job["version"]!=1
        or not isinstance(job["scene_id"],str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}",job["scene_id"])
        or not isinstance(job["prompt"],str) or not 1<=len(job["prompt"])<=1800
        or not isinstance(job["direction_sha256"],str) or not HEX.fullmatch(job["direction_sha256"])
        or type(job["seconds"]) not in (int,float) or not 2<=job["seconds"]<=8
        or type(job["seed"]) is not int or not 0<=job["seed"]<2**31
        or (job["width"],job["height"]) not in ((1280,720),(720,1280))
        or job["fps"]!=FPS or job["frames"]!=_frames(job["seconds"])
        or job["target_model"]!=MODEL):
        raise ValueError("Job parameters outside candidate profile")
    data=visual_asset._read(bundle/"keyframe.png")
    if _digest(data)!=job["keyframe_sha256"]:
        raise ValueError("Keyframe digest mismatch")
    im,ext=visual_asset._decode(data)
    if ext!="png" or im.size!=(job["width"],job["height"]):
        raise ValueError("Keyframe dimensions mismatch")
    return job


def command(bundle, job, checkout, python, output_dir):
    """Exact upstream CLI; arguments are passed as an argv list, never shell."""
    return [str(python),str(checkout/"inference.py"),
            "--pipeline_config",str(checkout/CONFIG),
            "--prompt="+job["prompt"],"--conditioning_media_paths",str(bundle/"keyframe.png"),
            "--conditioning_start_frames","0","--height",str(job["height"]),
            "--width",str(job["width"]),"--num_frames",str(job["frames"]),
            "--frame_rate",str(FPS),"--seed",str(job["seed"]),
            "--offload_to_cpu","True","--output_path",str(output_dir)]


def _gpu(python):
    probe="import torch,json; print(json.dumps({'cuda':torch.cuda.is_available(),'bf16':torch.cuda.is_available() and torch.cuda.get_device_capability(0)[0]>=8 and torch.cuda.is_bf16_supported(),'vram':torch.cuda.get_device_properties(0).total_memory if torch.cuda.is_available() else 0}))"
    try:
        r=subprocess.run([str(python),"-c",probe],capture_output=True,text=True,timeout=30,check=True)
        facts=json.loads(r.stdout)
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        raise RuntimeError("GPU worker unavailable: install the upstream environment with CUDA PyTorch") from exc
    if not facts["cuda"] or not facts["bf16"] or facts["vram"]<12*1024**3:
        raise RuntimeError("GPU worker unavailable: candidate policy requires CUDA BF16 and >=12 GiB VRAM (not a fit guarantee)")
    return facts


def _inspect(job, source, provider, output, worker=None):
    """Independent technical evidence and content-addressed local handoff, never approval."""
    from .cinematic_preflight import assess
    from .frame_motion import sample_shot
    from .grid_artifact import assess_video as assess_grid
    from .exposure_drift import assess_video as assess_exposure
    data=video_asset._read(Path(source))
    if output.exists() or output.is_symlink():
        raise ValueError("Result destination must be new")
    with tempfile.TemporaryDirectory(prefix="generator-inspect-") as tmp:
        private=Path(tmp)/"source.mp4";private.write_bytes(data)
        info=video_asset._probe(private)
        if info["source_seconds"]+1e-6 < job["seconds"]:
            raise ValueError("Result is too short; no looping or freeze padding")
        if provider==MODEL and (info["source_dimensions"]!=[job["width"],job["height"]]
                or abs(info["source_fps"]-FPS)>.01):
            raise ValueError("GPU result does not match requested native geometry/rate")
        quality=assess(private,0,job["seconds"],source_info=info,output_size=(job["width"],job["height"]))
        if quality["blocking_findings"]:
            raise ValueError("Result does not meet native cinematic resolution floor")
        grid=assess_grid(private,0,job["seconds"],info["source_dimensions"])
        if grid["status"]!="not_flagged":
            raise ValueError("Result has periodic grid corruption candidate or uncertain/missing grid evidence; do not stage")
        motion=sample_shot(private,0,job["seconds"],output_size=(job["width"],job["height"]))
        if motion.get("status")!="sampled" or motion.get("candidate_seconds",0)<job["seconds"]*.15:
            raise ValueError("Insufficient motion candidate; obtain a different shot")
        exposure=assess_exposure(private,0,job["seconds"],info["source_fps"])
        ref=video_asset.stage(private,origin="ai_generated")
    result={"version":1,"job_sha256":job["job_sha256"],"scene_id":job["scene_id"],
            "provider":provider,"source_sha256":_digest(data),"video_asset":ref,
            "source_info":info,"quality":quality,"grid_artifact":grid,"exposure_drift":exposure,
            "motion":{k:v for k,v in motion.items() if k!="pairs"},
            "status":"awaiting_visual_review","approved":False,"provider_identity_verified":False,
            "binding":{"scene_id":job["scene_id"],"video_asset":ref}}
    if worker is not None:
        result["worker"]=worker
    _write(output,result)
    return result


def import_external(bundle, source, output):
    """Operator attests authorized AI footage; not evidence that LTX generated it."""
    job=load_job(bundle)
    return _inspect(job,Path(source),"external_operator_attested",Path(output))


def binding_for(direction, bundle, receipt):
    """Return the existing orchestrator binding only for the exact current shot."""
    d=prepare(direction)
    job=load_job(bundle)
    result=_json(Path(receipt))
    if (job["direction_sha256"]!=_digest(_canonical(d))
            or not isinstance(result,dict)
            or result.get("job_sha256")!=job["job_sha256"]
            or result.get("scene_id")!=job["scene_id"]
            or result.get("status")!="awaiting_visual_review"):
        raise ValueError("Generation result does not match the current scene direction")
    from .grid_artifact import METHOD
    grid=result.get("grid_artifact")
    if not isinstance(grid,dict) or grid.get("method")!=METHOD or grid.get("status")!="not_flagged":
        raise ValueError("Re-import generated footage with current periodic grid inspection")
    ref=video_asset.validate_asset(result.get("video_asset"))
    if (ref["sha256"]!=result.get("source_sha256")
            or _digest(video_asset._read(video_asset._root()/ref["file"]))!=ref["sha256"]):
        raise ValueError("Staged generation result changed")
    return {"scene_id":job["scene_id"],"video_asset":ref}


def generate(bundle, checkout, python=sys.executable, output=None):
    """Explicit operator command. Offline cache only; no model installation/API."""
    job=load_job(bundle)
    bundle=Path(bundle).resolve();checkout=Path(checkout).resolve()
    python=Path(python).absolute()
    destination=Path(output) if output is not None else bundle/"result.json"
    if destination.exists() or destination.is_symlink():
        raise ValueError("Result destination must be new")
    gpu=_gpu(python)
    if not (checkout/"inference.py").is_file() or not (checkout/CONFIG).is_file():
        raise ValueError("Provide a trusted, installed upstream LTX checkout")
    # The operator must already have model files cached and accepted weights terms.
    # No automatic downloads, paid hosting, retry, or arbitrary remote provider.
    env={**os.environ,"HF_HUB_OFFLINE":"1","TRANSFORMERS_OFFLINE":"1","HF_HUB_DISABLE_TELEMETRY":"1"}
    revision=subprocess.run(["git","rev-parse","HEAD"],cwd=checkout,
                            capture_output=True,text=True,check=True,timeout=10).stdout.strip()
    if not re.fullmatch(r"[0-9a-f]{40,64}",revision):
        raise ValueError("Expected an upstream Git checkout")
    worker={"gpu":gpu,"upstream_revision":revision,
            "config_sha256":_digest((checkout/CONFIG).read_bytes())}
    with tempfile.TemporaryDirectory(prefix="creator-gpu-") as tmp:
        out=Path(tmp)
        subprocess.run(command(bundle,job,checkout,python,out),cwd=checkout,env=env,check=True,timeout=1800)
        paths=[p for p in out.rglob("*.mp4") if p.is_file() and not p.is_symlink()]
        if len(paths)!=1:
            raise ValueError("Expected exactly one GPU-generated MP4; inspect the upstream run")
        result=_inspect(job,paths[0],MODEL,destination,worker=worker)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="action",required=True)
    a=sub.add_parser("package")
    a.add_argument("direction",type=Path);a.add_argument("scene_id");a.add_argument("keyframe",type=Path);a.add_argument("destination",type=Path);a.add_argument("--seed",type=int,default=42)
    b=sub.add_parser("run")
    b.add_argument("bundle",type=Path);b.add_argument("checkout",type=Path);b.add_argument("--python",default=sys.executable);b.add_argument("--output",type=Path)
    c=sub.add_parser("import-external")
    c.add_argument("bundle",type=Path);c.add_argument("source",type=Path);c.add_argument("output",type=Path)
    d=sub.add_parser("binding")
    d.add_argument("direction",type=Path);d.add_argument("bundle",type=Path);d.add_argument("receipt",type=Path)
    args=p.parse_args()
    if args.action=="package":
        result=package(_json(args.direction),args.scene_id,args.keyframe,args.destination,args.seed)
    elif args.action=="run":
        result=generate(args.bundle,args.checkout,args.python,args.output)
    elif args.action=="import-external":
        result=import_external(args.bundle,args.source,args.output)
    else:
        result=binding_for(_json(args.direction),args.bundle,args.receipt)
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    main()


