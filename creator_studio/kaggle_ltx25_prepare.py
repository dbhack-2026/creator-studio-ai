"""CPU-only private Kaggle input staging and cold-session budget planning.

No GPU allocation, remote requests, model downloads, or render. A successful
plan is not runtime readiness; the pinned worker preflight remains mandatory.
"""
import argparse
import hashlib
import json
import math
import re
import shutil
import stat
import time
import zipfile
from pathlib import Path, PurePosixPath

from . import kaggle_ltx25 as worker, ltx25_story as ltx

MAX_ARCHIVE_BYTES = 32 * 1024 * 1024
MAX_MEMBER_BYTES = 12 * 1024 * 1024
MAX_JSON_BYTES = 128 * 1024
MAX_MEMBERS = 128
# Conservative operator planning allowances, not measured end-to-end setup.
MIN_COLD_SETUP_SECONDS = 360
MIN_RENDER_SECONDS = math.ceil(ltx.PROFILE["benchmark_seconds"])


def _sha(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("Expected exact SHA-256")
    return value


def _read_member(archive, info, limit):
    if info.file_size > limit:
        raise ValueError("Private input member exceeds size limit")
    with archive.open(info) as stream:
        data = stream.read(limit + 1)
    if len(data) != info.file_size or len(data) > limit:
        raise ValueError("Private input member length mismatch")
    return data


def stage(archive_path, prefix, destination, *, archive_sha, job_sha, anchor_sha):
    """Stage only the three validated files for one exact job, without extractall."""
    archive_sha, job_sha, anchor_sha = map(_sha, (archive_sha, job_sha, anchor_sha))
    if not isinstance(prefix, str) or not re.fullmatch(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*", prefix):
        raise ValueError("Use the exact relative shot path inside the ZIP")
    source = Path(archive_path)
    if source.is_symlink() or not source.is_file() or source.stat().st_size > MAX_ARCHIVE_BYTES:
        raise ValueError("Expected a bounded private ZIP")
    with source.open("rb") as stream:
        data = stream.read(MAX_ARCHIVE_BYTES + 1)
    if len(data) > MAX_ARCHIVE_BYTES or hashlib.sha256(data).hexdigest() != archive_sha:
        raise ValueError("Private archive SHA-256 mismatch")
    import io
    names = [prefix + "/" + n for n in ("job.json", "graph.json", anchor_sha + ".png")]
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        infos = archive.infolist()
        if len(infos) > MAX_MEMBERS:
            raise ValueError("Too many archive members")
        index = {}
        for item in infos:
            path = PurePosixPath(item.filename)
            mode = item.external_attr >> 16
            if (item.filename in index or path.is_absolute() or ".." in path.parts
                    or "\\" in item.filename or stat.S_ISLNK(mode)
                    or item.flag_bits & 1):
                raise ValueError("Unsafe or duplicate ZIP member")
            index[item.filename] = item
        if any(n not in index or index[n].is_dir() for n in names):
            raise ValueError("Exact private shot files not present")
        payloads = [_read_member(archive, index[n], MAX_JSON_BYTES if i < 2 else MAX_MEMBER_BYTES)
                    for i, n in enumerate(names)]
    destination = Path(destination)
    destination.mkdir(mode=0o700, exist_ok=False)
    try:
        for n, data in zip(names, payloads):
            (destination / PurePosixPath(n).name).write_bytes(data)
        job = ltx.load_bundle(destination)
        if job["job_sha256"] != job_sha or job["anchor_sha256"] != anchor_sha:
            raise ValueError("Private shot does not match reviewed job and anchor")
    except BaseException:
        shutil.rmtree(destination)
        raise
    return {"job_sha256": job_sha, "anchor_sha256": anchor_sha,
            "archive_sha256": archive_sha, "staged_files": 3, "rendered": False}


def plan(*, remaining_seconds, session_started, quota_observed_at,
         cold, setup_seconds=None, now=None):
    """Charge elapsed quota observation time and preserve both render and exit reserves.

    A cold session needs an explicit conservative setup estimate. No automatic
    restore or execution is performed. The caller must refresh quota before render.
    """
    now = time.time() if now is None else now
    timestamps = (now, session_started, quota_observed_at)
    if (any(type(x) not in (int, float) or not math.isfinite(x) for x in timestamps)
            or not session_started <= quota_observed_at <= now
            or type(remaining_seconds) is not int or not 0 < remaining_seconds <= 7 * 24 * 3600
            or type(cold) is not bool):
        raise ValueError("Actual allocation start and observed free quota are required")
    if cold:
        if type(setup_seconds) is not int or setup_seconds < MIN_COLD_SETUP_SECONDS:
            raise ValueError("Cold setup requires a conservative explicit estimate of at least 360 seconds")
    elif setup_seconds not in (None, 0):
        raise ValueError("Warm plan must not include cold setup")
    setup = setup_seconds if cold else 0
    free_now = max(0, remaining_seconds - math.ceil(now - quota_observed_at))
    session_now = max(0, math.floor(worker.MAX_SESSION_SECONDS - (now - session_started)))
    usable = min(free_now, session_now)
    required = setup + MIN_RENDER_SECONDS + worker.RESERVE_SECONDS
    return {"cold": cold, "setup_allowance_seconds": setup,
            "benchmark_render_seconds_rounded_up": MIN_RENDER_SECONDS,
            "preservation_reserve_seconds": worker.RESERVE_SECONDS,
            "free_seconds_after_observation": free_now, "session_seconds_left": session_now,
            "required_seconds": required, "headroom_seconds": usable - required,
            "fits": usable >= required, "runtime_ready": False,
            "action": "verify_runtime_and_refresh_quota" if usable >= required else "hold_no_render"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    s = sub.add_parser("stage")
    s.add_argument("archive", type=Path)
    s.add_argument("prefix")
    s.add_argument("destination", type=Path)
    for flag in ("archive-sha", "job-sha", "anchor-sha"):
        s.add_argument("--" + flag, required=True)
    p = sub.add_parser("plan")
    p.add_argument("--remaining-seconds", type=int, required=True)
    p.add_argument("--session-started", type=float, required=True)
    p.add_argument("--quota-observed-at", type=float, required=True)
    p.add_argument("--cold", action="store_true")
    p.add_argument("--setup-seconds", type=int)
    a = parser.parse_args()
    if a.mode == "stage":
        result = stage(a.archive, a.prefix, a.destination, archive_sha=a.archive_sha,
                       job_sha=a.job_sha, anchor_sha=a.anchor_sha)
    else:
        result = plan(remaining_seconds=a.remaining_seconds, session_started=a.session_started,
                      quota_observed_at=a.quota_observed_at, cold=a.cold, setup_seconds=a.setup_seconds)
    print(json.dumps(result, indent=2))
    if a.mode == "plan" and not result["fits"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
