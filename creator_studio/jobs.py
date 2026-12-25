"""Persistent single-process job store."""
import json
import threading
import uuid
import os
import signal
import subprocess
import sys
from .limits import cloud_mode, admit, clean_intermediates, bounded_int, compact_mode
from concurrent.futures import ThreadPoolExecutor
from .engine import ROOT, atomic_json, render, validate

POOL = ThreadPoolExecutor(max_workers=1)
LOCK = threading.Lock()
ACTIVE = set()

def folder_for(job_id: str):
    if len(job_id)!=32 or any(c not in "0123456789abcdef" for c in job_id):
        raise ValueError("Invalid job ID")
    path = ROOT/job_id
    if not (path/"status.json").is_file():
        raise FileNotFoundError("Job not found")
    return path

def status(job_id: str) -> dict:
    folder = folder_for(job_id)
    with LOCK:
        value = json.loads((folder/"status.json").read_text())
        if value["state"] in ("queued","running") and job_id not in ACTIVE:
            value["state"]="interrupted"
            value["error"]="Worker stopped before completing this render"
            atomic_json(folder/"status.json",value)
    return value

def _worker(job_id, folder, spec):
    try:
        atomic_json(folder/"status.json",{"id":job_id,"state":"running"})
        if cloud_mode():
            # Start a process group so FFmpeg children are also stopped on timeout.
            proc=subprocess.Popen([sys.executable,"-m","creator_studio.cloud_worker",job_id],
                                  start_new_session=True)
            try:
                code=proc.wait(timeout=180 if compact_mode() else bounded_int("CREATOR_JOB_TIMEOUT",900,60,1800))
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGKILL)
                proc.wait()
                raise RuntimeError("Render exceeded wall-clock limit")
            if code:
                raise RuntimeError("Render worker failed; inspect server logs")
            result=json.loads((folder/"result.json").read_text())
        elif spec.get("production_profile") == "editorial_v1":
            from .production_job import render_job
            result = render_job(spec,folder)
        else:
            result = render(spec,folder)
        atomic_json(folder/"status.json",{"id":job_id,"state":"completed","result":result,
                    "preview_path":f"/jobs/{job_id}/video"})
    except Exception as exc:
        atomic_json(folder/"status.json",{"id":job_id,"state":"failed","error":str(exc)[-2000:]})
    finally:
        try:
            if cloud_mode():
                clean_intermediates(folder)
        finally:
            with LOCK:
                ACTIVE.discard(job_id)

def submit(spec: dict) -> dict:
    spec=validate(spec)
    with LOCK:
        if len(ACTIVE)>=(1 if compact_mode() else (2 if cloud_mode() else 3)):
            raise RuntimeError("Queue full; retry after a job finishes")
        admit(ROOT,spec)
        job_id=uuid.uuid4().hex
        folder=ROOT/job_id
        folder.mkdir()
        atomic_json(folder/"spec.json",spec)
        atomic_json(folder/"status.json",{"id":job_id,"state":"queued"})
        ACTIVE.add(job_id)
        try:
            POOL.submit(_worker,job_id,folder,spec)
        except Exception:
            ACTIVE.discard(job_id)
            atomic_json(folder/"status.json",{"id":job_id,"state":"failed","error":"Worker unavailable"})
            raise
    return {"id":job_id,"state":"queued"}

