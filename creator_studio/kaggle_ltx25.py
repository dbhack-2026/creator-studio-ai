"""Run a GitHub-defined LTX-2.5 bundle on an already provisioned private T4.

No GPU allocation, downloads, credential handling, paid services or uploads.
The operator measures the provider quota and allocated session start time.
"""
import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler

from . import generative_shot as worker, ltx25_story as ltx, video_asset, visual_asset

REPO = Path(__file__).resolve().parents[1]
PORT = 8191
MAX_SESSION_SECONDS = 1800
RESERVE_SECONDS = 120
BENCHMARK_ENV = {"CUDA_VISIBLE_DEVICES":"0", "HF_HUB_OFFLINE":"1", "TRANSFORMERS_OFFLINE":"1",
                 "PYTORCH_CUDA_ALLOC_CONF":"expandable_segments:True"}
BENCHMARK_EXTRA_FLAGS = ["--disable-auto-launch"]
MODEL_FOLDERS = {"transformer":"diffusion_models", "text":"text_encoders", "video_vae":"vae",
                 "audio_vae":"vae", "upscale":"latent_upscale_models"}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise RuntimeError("Local ComfyUI must not redirect")


def _device(gpu_index):
    if type(gpu_index) is not int or gpu_index not in (0, 1):
        raise ValueError('GPU index must be 0 or 1')
    return PORT + gpu_index, {**BENCHMARK_ENV, 'CUDA_VISIBLE_DEVICES':str(gpu_index)}


def _request(route, payload=None, *, port=PORT):
    # Fixed loopback routes only, no proxy, redirects, caller URLs or remote inference.
    if not re.fullmatch(r"/(system_stats|prompt|history/[0-9a-fA-F-]{36})", route):
        raise ValueError("Unexpected local runtime route")
    data = None if payload is None else json.dumps(payload).encode()
    req = Request(f"http://127.0.0.1:{port}/api"+route, data=data,
                  headers={"Content-Type":"application/json"})
    with build_opener(ProxyHandler({}), NoRedirect()).open(req, timeout=5) as response:
        raw = response.read(1024*1024+1)
    if len(raw)>1024*1024:
        raise ValueError("Runtime response exceeds size limit")
    return json.loads(raw)


def _revision(root, expected):
    if not isinstance(expected,str) or not re.fullmatch(r"[0-9a-f]{40}",expected):
        raise ValueError("Supply a full pinned Git commit SHA")
    head = subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True,timeout=10).strip()
    dirty = subprocess.check_output(["git","-C",str(root),"status","--porcelain","--untracked-files=no"],text=True,timeout=10)
    if head != expected or dirty:
        raise ValueError("Git checkout differs from the pinned clean revision")
    return head


def deadline_for(session_started, remaining_seconds, *, now=None):
    """remaining_seconds is the observed remaining quota *now*, not initial quota."""
    now = time.time() if now is None else now
    if (type(session_started) not in (int,float) or type(remaining_seconds) is not int
            or not 0 < remaining_seconds <= 7*24*3600 or not 0 <= now-session_started < MAX_SESSION_SECONDS):
        raise ValueError("Provide current free quota and actual allocated-session start")
    seconds = min(session_started+MAX_SESSION_SECONDS-now,remaining_seconds)-RESERVE_SECONDS
    if seconds < ltx.PROFILE["benchmark_seconds"]:
        raise ValueError("Insufficient free session budget for benchmark plus reserve")
    return seconds


def inspect_bundle(bundle, code_sha, gpu_index=0):
    """CPU-only validation: no provider, GPU, runtime setup, or quota claims."""
    worker._local()
    job = ltx.load_bundle(bundle)
    code_sha = _revision(REPO, code_sha)
    return {"job_sha256":job["job_sha256"],"code_sha":code_sha,
            "profile":ltx.PROFILE["id"],"runtime_flags":ltx.PROFILE["flags"]+BENCHMARK_EXTRA_FLAGS,
            "runtime_env":_device(gpu_index)[1],"graph_sha256":worker._digest(worker._canonical(ltx.graph(job["prompt"],job["seed"],job["anchor_sha256"]+".png")))}


def preflight(bundle, comfy, code_sha, model_revision, session_started, remaining_seconds, gpu_index=0):
    evidence = inspect_bundle(bundle, code_sha, gpu_index)
    comfy = Path(comfy).resolve()
    if not (comfy/"main.py").is_file():
        raise ValueError("Provide previously provisioned ComfyUI checkout")
    _revision(comfy,ltx.PROFILE["comfy_revision"])
    if model_revision != ltx.PROFILE["model_revision"]:
        raise ValueError("Only the approved model revision is allowed")
    # Cached weights may be symlinks. Verify expected names and nonempty files;
    # exact upstream model bytes remain operator-attested, not cryptographically verified.
    for kind,name in ltx.WEIGHTS.items():
        path = comfy/"models"/MODEL_FOLDERS[kind]/name
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f"Required cached weight missing: {name}; no automatic download")
    seconds = deadline_for(session_started,remaining_seconds)
    return {**evidence,"comfy_sha":ltx.PROFILE["comfy_revision"],
            "model_revision_operator_attested":model_revision,"render_budget_seconds":round(seconds,3)}


def _check_t4(gpu_index=0):
    port, _ = _device(gpu_index)
    result = subprocess.check_output(["nvidia-smi","-i",str(gpu_index),"--query-gpu=name,memory.total","--format=csv,noheader,nounits"],text=True,timeout=10).strip()
    if not re.fullmatch(r"Tesla T4,\s*(?:15\d{3}|16\d{3})", result):
        raise ValueError("Only the previously benchmarked single Tesla T4 profile is enabled")
    with socket.socket() as sock:
        if sock.connect_ex(("127.0.0.1",port)) == 0:
            raise ValueError("Local worker port occupied; do not queue competing jobs")
    return result


def _wait_ready(process, deadline, port=PORT):
    while time.monotonic()<deadline:
        if process.poll() is not None:
            raise RuntimeError("Local ComfyUI exited; inspect private render.log")
        try:
            _request("/system_stats",port=port)
            return
        except (URLError, TimeoutError, ConnectionError):
            time.sleep(1)
    raise TimeoutError("Runtime startup exceeded budget")


def _submit(graph, process, deadline, port=PORT):
    if time.monotonic()>=deadline:
        raise TimeoutError("No time left to submit")
    answer = _request("/prompt", {"prompt":graph,"client_id":str(uuid.uuid4())},port=port)
    prompt_id = answer.get("prompt_id")
    if not isinstance(prompt_id,str) or not re.fullmatch(r"[0-9a-fA-F-]{36}",prompt_id) or answer.get("node_errors"):
        raise RuntimeError("ComfyUI rejected the exact approved graph")
    while time.monotonic()<deadline:
        if process.poll() is not None:
            raise RuntimeError("Runtime exited during rendering")
        history = _request("/history/"+prompt_id,port=port).get(prompt_id)
        if history is not None:
            status = history.get("status",{})
            if status.get("status_str") != "success" or status.get("completed") is not True:
                raise RuntimeError("Graph execution failed; no automatic retry")
            return prompt_id, history
        time.sleep(1)
    raise TimeoutError("Render exceeded free session budget; no automatic retry")


def execute(bundle, comfy, destination, *, code_sha, model_revision, session_started, remaining_seconds, gpu_index=0):
    """Explicit one-shot execution. The notebook must already have a free GPU."""
    start = time.monotonic()
    evidence = preflight(bundle,comfy,code_sha,model_revision,session_started,remaining_seconds,gpu_index)
    port, runtime_env = _device(gpu_index)
    gpu = _check_t4(gpu_index)
    job = ltx.load_bundle(bundle)
    graph = ltx.graph(job["prompt"],job["seed"],job["anchor_sha256"]+".png")
    if worker._digest(worker._canonical(graph)) != evidence["graph_sha256"]:
        raise ValueError("Bundle changed after preflight")
    dest = Path(destination).resolve()
    dest.mkdir(mode=0o700,exist_ok=False)
    input_dir, output_dir, tmp = (dest/name for name in ("input","output","temp"))
    for path in (input_dir,output_dir,tmp): path.mkdir(mode=0o700)
    anchor = visual_asset._read(Path(bundle)/(job["anchor_sha256"]+".png"))
    if worker._digest(anchor) != job["anchor_sha256"]:
        raise ValueError("Anchor changed after preflight")
    (input_dir/(job["anchor_sha256"]+".png")).write_bytes(anchor)
    comfy = Path(comfy).resolve()
    command = [sys.executable,str(comfy/"main.py"),*ltx.PROFILE["flags"],*BENCHMARK_EXTRA_FLAGS,"--listen","127.0.0.1","--port",str(port),
               "--input-directory",str(input_dir),"--output-directory",str(output_dir),"--temp-directory",str(tmp)]
    env = {**os.environ,**runtime_env}
    # Subtract the preflight time too; reserve is for preservation/session shutdown.
    deadline = start+evidence["render_budget_seconds"]
    worker._write(dest/"preflight.json",evidence)
    if time.monotonic()>=deadline:
        raise TimeoutError("Budget exhausted before launching worker")
    with (dest/"render.log").open("xb") as log:
        proc = subprocess.Popen(command,cwd=comfy,env=env,stdout=log,stderr=subprocess.STDOUT)
        try:
            _wait_ready(proc,deadline,port)
            prompt_id,_ = _submit(graph,proc,deadline,port)
        finally:
            if proc.poll() is None:
                proc.terminate()
                try: proc.wait(timeout=10)
                except subprocess.TimeoutExpired: proc.kill(); proc.wait(timeout=10)
    paths = [p for p in output_dir.rglob("*.mp4") if p.is_file() and not p.is_symlink()]
    if len(paths)!=1:
        raise ValueError("Expected one private MP4; preserve logs and inspect without retry")
    data = video_asset._read(paths[0])
    digest = worker._digest(data)
    ltx._last_frame(paths[0],digest)
    # Move rather than duplicate the accepted native output. Keep the private receipt.
    result_path = dest/"clip.mp4"
    paths[0].replace(result_path)
    receipt = {**evidence,"prompt_id":prompt_id,"gpu":gpu,"source_sha256":digest,"source_file":"clip.mp4",
               "elapsed_seconds":round(time.monotonic()-start,3),"status":"awaiting_independent_intake_and_visual_review",
               "approved":False,"quota_debit_verified":False}
    worker._write(dest/"render-receipt.json",receipt)
    shutil.rmtree(tmp)
    return receipt



def verify_return(bundle, run_directory, expected_code_sha, gpu_index=0):
    """Verify returned native bytes match the operator-selected pinned job.

    The local receipt is an integrity record, not an authenticated provider
    certificate. Independent technical and visual intake is still mandatory.
    """
    job = ltx.load_bundle(bundle)
    if not isinstance(expected_code_sha,str) or not re.fullmatch(r"[0-9a-f]{40}",expected_code_sha):
        raise ValueError("Expected exact originating GitHub commit SHA")
    root = Path(run_directory)
    r = worker._json(root/"render-receipt.json")
    expected_graph = worker._digest(worker._canonical(ltx.graph(job["prompt"],job["seed"],job["anchor_sha256"]+".png")))
    if (not isinstance(r,dict) or r.get("job_sha256") != job["job_sha256"]
            or r.get("code_sha") != expected_code_sha or r.get("graph_sha256") != expected_graph
            or r.get("comfy_sha") != ltx.PROFILE["comfy_revision"]
            or r.get("model_revision_operator_attested") != ltx.PROFILE["model_revision"]
            or r.get("profile") != ltx.PROFILE["id"] or r.get("source_file") != "clip.mp4"
            or r.get("runtime_flags") != ltx.PROFILE["flags"]+BENCHMARK_EXTRA_FLAGS
            or r.get("runtime_env") != _device(gpu_index)[1]
            or r.get("approved") is not False
            or r.get("status") != "awaiting_independent_intake_and_visual_review"):
        raise ValueError("Returned worker receipt does not match the pinned job")
    data = video_asset._read(root/"clip.mp4")
    if worker._digest(data) != r.get("source_sha256"):
        raise ValueError("Returned MP4 hash mismatch")
    return data

def main():
    p=argparse.ArgumentParser(description=__doc__)
    modes=p.add_subparsers(dest="mode",required=True)
    inspect=modes.add_parser("inspect",help="CPU-only bundle and Git revision validation")
    inspect.add_argument("bundle",type=Path);inspect.add_argument("--code-sha",required=True)
    for mode in ("preflight","execute"):
        run=modes.add_parser(mode)
        run.add_argument("bundle",type=Path);run.add_argument("comfy",type=Path)
        run.add_argument("--gpu-index",type=int,choices=(0,1),default=0)
        run.add_argument("--code-sha",required=True);run.add_argument("--model-revision",required=True)
        run.add_argument("--session-started",type=float,required=True);run.add_argument("--remaining-seconds",type=int,required=True)
        if mode=="execute": run.add_argument("--destination",type=Path,required=True)
    a=p.parse_args()
    if a.mode=="inspect":
        print(json.dumps(inspect_bundle(a.bundle,a.code_sha),indent=2))
        return
    kwargs=dict(code_sha=a.code_sha,model_revision=a.model_revision,session_started=a.session_started,remaining_seconds=a.remaining_seconds,gpu_index=a.gpu_index)
    if a.mode=="execute":
        result=execute(a.bundle,a.comfy,a.destination,**kwargs)
    else: result=preflight(a.bundle,a.comfy,**kwargs)
    print(json.dumps(result,indent=2))


if __name__=="__main__": main()
