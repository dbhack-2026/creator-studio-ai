"""Experimental two-device evaluation for an already provisioned, permitted GPU host.
Never allocates hardware, downloads weights or publishes. Only independent bundles.
"""
import argparse
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from . import kaggle_ltx25 as worker, ltx25_story as ltx

MIN_HOST_BYTES = 96 * 2**30  # conservative until real peak RSS is benchmarked
SHUTDOWN_SECONDS = 120


def validate_pair(jobs):
    if len(jobs) != 2 or len({j["job_sha256"] for j in jobs}) != 2:
        raise ValueError("Exactly two distinct jobs are required")
    if any(j["predecessor"] is not None for j in jobs):
        raise ValueError("Continuation shots must wait for verified predecessor output")
    if len({(j["direction_sha256"], j["scene_id"]) for j in jobs}) != 2:
        raise ValueError("Do not render competing variants as a production pair")


def memory_available():
    fields = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())
    available = int(fields["MemAvailable"].split()[0]) * 1024
    # Linux cgroup v2 memory limit (if present) is often lower than host RAM.
    for root in (Path("/sys/fs/cgroup"),):
        limit, current = root / "memory.max", root / "memory.current"
        if limit.is_file() and current.is_file():
            value = limit.read_text().strip()
            if value != "max":
                available = min(available, max(0, int(value) - int(current.read_text())))
        v1limit, v1used = root / "memory/memory.limit_in_bytes", root / "memory/memory.usage_in_bytes"
        if v1limit.is_file() and v1used.is_file():
            available = min(available, max(0, int(v1limit.read_text()) - int(v1used.read_text())))
    return available


def budget(started, observed, remaining, now):
    if not 0 <= now-observed <= 300 or not 0 <= now-started < worker.MAX_SESSION_SECONDS:
        raise ValueError("Fresh quota and actual allocation start required")
    if type(remaining) is not int or remaining <= 0:
        raise ValueError("Remaining free quota must be positive seconds")
    # Charge pessimistically for both devices, including elapsed and exit reserve.
    seconds = min(worker.MAX_SESSION_SECONDS-(now-started), remaining//2) - SHUTDOWN_SECONDS
    if seconds < ltx.PROFILE["benchmark_seconds"] + 20:
        raise ValueError("Insufficient dual-device budget, no launch")
    return int(seconds)


def run_pair(bundles, comfy, dest, *, code_sha, model_revision, started, observed, remaining):
    jobs = [ltx.load_bundle(b) for b in bundles]
    validate_pair(jobs)
    seconds = budget(started, observed, remaining, time.time())
    if memory_available() < MIN_HOST_BYTES:
        raise ValueError("Hold: insufficient conservatively measured host RAM for two offloaded LTX workers")
    # Check both physical GPUs and loopback ports before either worker starts.
    for i in (0, 1):
        worker._check_t4(i)
        worker.preflight(bundles[i], comfy, code_sha, model_revision, started, seconds+SHUTDOWN_SECONDS, i)
    dest = Path(dest).resolve()
    dest.mkdir(mode=0o700, exist_ok=False)
    deadline = time.monotonic() + budget(started, observed, remaining, time.time())
    processes = []
    try:
        for i, bundle in enumerate(bundles):
            cmd = [sys.executable, "-m", "creator_studio.kaggle_ltx25", "execute",
                   str(Path(bundle).resolve()), str(Path(comfy).resolve()),
                   "--destination", str(dest/f"gpu{i}"), "--gpu-index", str(i),
                   "--code-sha", code_sha, "--model-revision", model_revision,
                   "--session-started", str(started), "--remaining-seconds",
                   str(max(1, int(deadline-time.monotonic()))+SHUTDOWN_SECONDS)]
            with (dest/f"gpu{i}.log").open("xb") as log:
                processes.append(subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT,
                                                  start_new_session=True))
        while True:
            states = [p.poll() for p in processes]
            if any(s not in (None, 0) for s in states):
                raise RuntimeError("One worker failed; no retries, stopping sibling")
            if states == [0, 0]:
                break
            if time.monotonic() >= deadline:
                raise TimeoutError("Dual-GPU deadline reached")
            time.sleep(1)
        for i, bundle in enumerate(bundles):
            worker.verify_return(bundle, dest/f"gpu{i}", code_sha, i)
        return {"status":"awaiting_visual_review","devices":[0,1],
                "job_sha256":[j["job_sha256"] for j in jobs],"approved":False}
    finally:
        # Each subprocess and its ComfyUI child share an independent process group.
        for p in processes:
            if p.poll() is None:
                try: os.killpg(p.pid, signal.SIGKILL)
                except ProcessLookupError: pass
        for p in processes:
            p.wait(timeout=10)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("bundles", nargs=2, type=Path)
    p.add_argument("--comfy", type=Path, required=True)
    p.add_argument("--destination", type=Path, required=True)
    p.add_argument("--code-sha", required=True)
    p.add_argument("--model-revision", required=True)
    p.add_argument("--session-started", type=float, required=True)
    p.add_argument("--quota-observed-at", type=float, required=True)
    p.add_argument("--remaining-seconds", type=int, required=True)
    p.add_argument("--confirm-permitted-evaluation", action="store_true", required=True)
    a = p.parse_args()
    print(json.dumps(run_pair(a.bundles, a.comfy, a.destination, code_sha=a.code_sha,
          model_revision=a.model_revision, started=a.session_started,
          observed=a.quota_observed_at, remaining=a.remaining_seconds), indent=2))


if __name__ == "__main__":
    main()
