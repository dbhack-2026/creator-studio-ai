"""Explicit, deadline-bound recovery of the observed LTX-2.5 Kaggle runtime.

No allocation, paid API, render, upload, or automatic retry. The caller must
stop the notebook session. Secrets stay inside a bounded child process.
"""
import argparse
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

from . import kaggle_ltx25 as worker, kaggle_ltx25_prepare as prep, ltx25_story as ltx

COMFY_URL = "https://github.com/Comfy-Org/ComfyUI.git"
MODEL_REPO = "Lightricks/LTX-2.5"
RUNTIME = Path("/tmp/creator-ltx25-runtime")
WEIGHT_ROOT = Path("/tmp/creator-ltx25-comfy-models")
WEIGHT_SIZES = {
    "diffusion_models/ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors": 21504034224,
    "text_encoders/gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors": 15372969374,
    "vae/ltx-2.5-video-vae-conv-bf16.safetensors": 1452269922,
    "vae/ltx-2.5-audio-vae-bf16.safetensors": 364866540,
    "latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors": 995778752,
}
# Upstream LFS SHA-256 metadata at the exact approved revision, independently
# checked against all five downloaded files in the CPU-only cache build.
MODEL_REVISION = "69ecadd4932572caf956135d41cbcdbd697aa442"
WEIGHT_SHA256 = {
    "diffusion_models/ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors": "c4279eeff115cbeaca494bd2183e7d768c38fe85a184dc6afbb7159157c44334",
    "text_encoders/gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors": "6ce688a0aa98a5fa36a9f1e6c3f42152a498cc2b53ee8c15674c64244f91487f",
    "vae/ltx-2.5-video-vae-conv-bf16.safetensors": "685b06ee3d9b2039647698fc4ea33175112462fc374e2777312c907897dfce8d",
    "vae/ltx-2.5-audio-vae-bf16.safetensors": "c52733d37f6a7fb7949c3dc0fb468c6cb2169e4d836983a73babb9f0d54837a5",
    "latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors": "eb5a71fe4068ee87ccdb1c3aa635e547ca76bd2d30ae20ae889f2c325c0677e8",
}
BASE_VERSIONS = {
    "torch": "2.11.0+cu130", "torchvision": "0.26.0+cu130",
    "numpy": "2.1.3", "einops": "0.8.2", "transformers": "5.20.2",
    "tokenizers": "0.23.3", "safetensors": "0.8.0", "Pillow": "13.0.0",
    "scipy": "1.16.3",
}
INSTALLED_VERSIONS = {
    "av": "19.1.0", "comfy-aimdo": "0.6.2", "comfy-angle": "0.1.1",
    "comfy-kitchen": "0.2.45", "comfyui-embedded-docs": "0.5.21",
    "comfyui-frontend-package": "1.62.3", "comfyui-workflow-templates": "0.11.145",
    "comfyui-workflow-templates-core": "0.3.433",
    "comfyui-workflow-templates-json": "0.1.168",
    "comfyui-workflow-templates-media-api": "0.3.84",
    "comfyui-workflow-templates-media-assets-01": "0.1.48",
    "comfyui-workflow-templates-media-assets-02": "0.1.36",
    "comfyui-workflow-templates-media-assets-03": "0.1.20",
    "comfyui-workflow-templates-media-assets-04": "0.1.2",
    "comfyui-workflow-templates-media-image": "0.3.160",
    "comfyui-workflow-templates-media-other": "0.3.229",
    "comfyui-workflow-templates-media-video": "0.3.101",
    "simpleeval": "1.0.8", "spandrel": "0.4.2", "torchsde": "0.2.6",
    "trampoline": "0.1.2",
}
# Mounted SHA-256 verification of the 39.69 GB cache alone took 310.7 s
# on the CPU controller. Allow 720 s conservatively for dependency setup,
# integrity reads and runtime checks; this is an estimate, not a GPU timing.
# The parent enforces the hard setup deadline and keeps the render/exit reserve.
MIN_RESTORE_SECONDS = 720
DISK_RESERVE = 8 * 2**30
KILL_RESERVE = 5


def _budget(*, session_started, quota_observed_at, remaining_seconds,
            setup_seconds, now=None):
    if type(setup_seconds) is not int or setup_seconds < MIN_RESTORE_SECONDS:
        raise ValueError(f"Explicit cold setup allowance must be at least {MIN_RESTORE_SECONDS} seconds")
    p = prep.plan(session_started=session_started, quota_observed_at=quota_observed_at,
                  remaining_seconds=remaining_seconds, cold=True,
                  setup_seconds=setup_seconds, now=now)
    if not p["fits"]:
        raise ValueError("Cold restore would consume reserved render or exit time")
    return p


def _run(args, deadline, *, label, cwd=None):
    """Kill the whole child process group on timeout or interruption."""
    seconds = deadline - time.monotonic() - KILL_RESERVE
    if seconds <= 0:
        raise TimeoutError("Setup allowance exhausted before " + label)
    # Fixed commands only; no output from credentials/download tooling is emitted.
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PIP_DISABLE_PIP_VERSION_CHECK="1")
    env.pop("PYTHONPATH", None)
    print("RESTORE_STAGE:", label, flush=True, file=sys.stderr)
    proc = subprocess.Popen([str(a) for a in args], cwd=cwd, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            start_new_session=True)
    try:
        if proc.wait(timeout=seconds):
            raise RuntimeError(label + " failed; no retry")
    except BaseException:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait(timeout=KILL_RESERVE)
        raise


def _check_weights(root, sizes=None):
    sizes = WEIGHT_SIZES if sizes is None else sizes
    missing = []
    for name, size in sizes.items():
        path = root / name
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError("Unexpected cached weight type")
        if not path.is_file() or path.stat().st_size != size:
            missing.append(name)
    return missing


def _sha256(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _mounted_cache(path):
    """Only consume a previously authorized, operator-mounted Kaggle input."""
    root = Path(path)
    mount = Path("/kaggle/input")
    if (not root.is_absolute() or root == mount or mount not in root.parents
            or root.resolve() != root or not root.is_dir()):
        raise ValueError("Expected existing non-symlink Kaggle input cache")
    for name in WEIGHT_SIZES:
        candidate = root / name
        if candidate.resolve() != candidate:
            raise ValueError("Unexpected cache symlink")
    if _check_weights(root):
        raise ValueError("Incomplete mounted cache; no fallback download")
    return root


def _pinned_profile():
    if (ltx.PROFILE["model_revision"] != MODEL_REVISION
            or set(WEIGHT_SIZES) != set(WEIGHT_SHA256)):
        raise ValueError("Pinned weight metadata differs from benchmark")


def _verify_cached_weights(root):
    """Read every mounted byte against code-pinned hashes, without network or secrets."""
    _pinned_profile()
    if _check_weights(root):
        raise ValueError("Incomplete mounted cache; no fallback download")
    for name, size in WEIGHT_SIZES.items():
        path = root / name
        if (path.resolve() != path or path.is_symlink()
                or path.stat().st_size != size or _sha256(path) != WEIGHT_SHA256[name]):
            raise ValueError("Weight bytes differ from pinned upstream metadata")


def _stage_mounted_weights(source, target):
    """Materialize approved weights on scratch, hashing during the sole mount read.

    ComfyUI classified the Kaggle dataset mount as slow storage and stalled
    at first-step model initialization. Resolve model paths to local scratch.
    This is bounded by the restoring parent's deadline and never downloads.
    """
    _pinned_profile()
    if source.resolve()!=source or target.resolve()!=target or source==target:
        raise ValueError("Unsafe model staging path")
    if _check_weights(source):
        raise ValueError("Incomplete mounted cache; no fallback download")
    target.mkdir(mode=0o700,exist_ok=True)
    missing=_check_weights(target)
    if shutil.disk_usage(target).free < sum(WEIGHT_SIZES[n] for n in missing)+DISK_RESERVE:
        raise ValueError("Insufficient scratch space for weights plus reserve")
    for name,size in WEIGHT_SIZES.items():
        src,dst=source/name,target/name
        if src.resolve()!=src or dst.resolve()!=dst:
            raise ValueError("Unexpected cache symlink")
        if dst.exists():
            if dst.stat().st_size!=size or _sha256(dst)!=WEIGHT_SHA256[name]:
                raise ValueError("Existing local weight bytes differ from pinned upstream metadata")
            continue
        dst.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        # A cancelled child can leave a partial file; never promote or overwrite it.
        partial=dst.with_name(dst.name+".partial")
        if partial.exists() or partial.is_symlink():
            raise ValueError("Incomplete previous local staging; inspect before retry")
        digest=hashlib.sha256()
        print("RESTORE_STAGE: copy and hash "+name,flush=True)
        try:
            with src.open("rb") as inf, partial.open("xb") as outf:
                total=0
                while data:=inf.read(8*1024*1024):
                    total+=len(data)
                    if total>size:
                        raise ValueError("Weight bytes differ from pinned upstream metadata")
                    digest.update(data)
                    outf.write(data)
                outf.flush()
                os.fsync(outf.fileno())
            if total!=size or digest.hexdigest()!=WEIGHT_SHA256[name]:
                raise ValueError("Weight bytes differ from pinned upstream metadata")
            partial.replace(dst)
        finally:
            if partial.is_file() and not partial.is_symlink():
                partial.unlink()


def _download_weights(root, *, cache_only=False):
    """Only called inside the bounded child in Kaggle. Never print token or errors."""
    # Mounted-cache jobs do not need HF_TOKEN, huggingface_hub, or a metadata request.
    # A damaged/missing cache is fatal; never fall back to downloading weights.
    if cache_only:
        return _verify_cached_weights(root)
    _pinned_profile()
    from huggingface_hub import HfApi, hf_hub_download
    from kaggle_secrets import UserSecretsClient
    token = UserSecretsClient().get_secret("HF_TOKEN")
    if not token:
        raise ValueError("Missing authorized Kaggle secret")
    revision = MODEL_REVISION
    info = HfApi().model_info(MODEL_REPO, revision=revision, files_metadata=True,
                             token=token, timeout=30)
    if info.sha != revision:
        raise ValueError("Unexpected model revision")
    objects = {s.rfilename: s for s in info.siblings}
    for name, size in WEIGHT_SIZES.items():
        obj = objects.get(name)
        digest = getattr(getattr(obj, "lfs", None), "sha256", None)
        if obj is None or obj.size != size or digest != WEIGHT_SHA256[name]:
            raise ValueError("Pinned weight metadata differs from benchmark")
    root.mkdir(mode=0o700, exist_ok=True)
    # Verify existing bytes before reuse; permit HF to resume partial downloads.
    # A wrong full-size file is never overwritten or silently reused.
    missing = _check_weights(root)
    if shutil.disk_usage(root).free < sum(WEIGHT_SIZES[n] for n in missing) + DISK_RESERVE:
        raise ValueError("Insufficient scratch space for weights plus reserve")
    for name, size in WEIGHT_SIZES.items():
        path = root / name
        if name in missing:
            path = Path(hf_hub_download(repo_id=MODEL_REPO, filename=name,
                        revision=revision, token=token, local_dir=root, etag_timeout=30))
        if (path.resolve() != (root / name).resolve() or path.is_symlink()
                or path.stat().st_size != size or _sha256(path) != WEIGHT_SHA256[name]):
            raise ValueError("Weight bytes differ from pinned upstream metadata")


def _check_versions(python, versions, deadline):
    # Compare distributions, not just import names. No torch import/CUDA allocation.
    code = ("import importlib.metadata as m,json,sys;"
            "v=json.loads(sys.argv[1]);"
            "sys.exit(0 if all(m.version(k)==x for k,x in v.items()) else 1)")
    _run([python, "-c", code, json.dumps(versions)], deadline, label="benchmark dependency versions")


def restore(bundle, *, code_sha, session_started, quota_observed_at,
            remaining_seconds, setup_seconds, weight_cache=None):
    """One explicit cold restore. Does not render; worker preflight follows."""
    started = time.monotonic()
    p = _budget(session_started=session_started, quota_observed_at=quota_observed_at,
                remaining_seconds=remaining_seconds, setup_seconds=setup_seconds)
    evidence = worker.inspect_bundle(bundle, code_sha)
    deadline = started + setup_seconds
    # Fail before network work if this is not the observed Kaggle base.
    if not Path("/kaggle/working").is_dir() or sys.version_info[:2] != (3,13):
        raise ValueError("Restore requires the observed Kaggle Python 3.13 environment")
    _check_versions(sys.executable, BASE_VERSIONS, deadline)
    worker._check_t4()
    comfy, venv = RUNTIME / "ComfyUI", RUNTIME / "venv_no_ensurepip"
    mounted = _mounted_cache(weight_cache) if weight_cache is not None else None
    weights = WEIGHT_ROOT
    for path in (RUNTIME, weights, comfy, venv):
        if path.is_symlink() or (path.exists() and not path.is_dir()):
            raise ValueError("Unexpected runtime path")
    # Refuse insufficient scratch before installing or fetching anything.
    weights.mkdir(mode=0o700, exist_ok=True)
    missing = _check_weights(weights)
    if shutil.disk_usage(RUNTIME.parent).free < sum(WEIGHT_SIZES[n] for n in missing) + DISK_RESERVE:
        raise ValueError("Insufficient scratch space for weights plus reserve")
    RUNTIME.mkdir(mode=0o700, exist_ok=True)
    # Only official pinned checkout; no moving branch or custom nodes.
    if not comfy.exists():
        _run(["git", "init", "-q", comfy], deadline, label="init ComfyUI")
        _run(["git", "-C", comfy, "fetch", "--depth=1", COMFY_URL,
              ltx.PROFILE["comfy_revision"]], deadline, label="fetch pinned ComfyUI")
        _run(["git", "-C", comfy, "checkout", "--detach", "FETCH_HEAD"],
             deadline, label="checkout pinned ComfyUI")
    worker._revision(comfy, ltx.PROFILE["comfy_revision"])
    python = venv / "bin/python"
    if not venv.exists():
        _run([sys.executable, "-m", "venv", "--without-pip", "--system-site-packages",
              venv], deadline, label="create isolated runtime")
    if not python.is_file():
        raise ValueError("Incomplete existing virtual environment; stop and inspect")
    # Match previously observed installed package versions, preserve system torch.
    pinned = {**BASE_VERSIONS, **INSTALLED_VERSIONS}
    constraints = RUNTIME / "benchmark-constraints.txt"
    content = "".join(f"{k}=={v}\n" for k,v in sorted(pinned.items()))
    if constraints.is_symlink() or (constraints.exists() and constraints.read_text() != content):
        raise ValueError("Unexpected runtime constraints")
    if not constraints.exists():
        with constraints.open("x") as f:
            f.write(content)
    _run([python, "-m", "pip", "install", "--no-cache-dir", "--disable-pip-version-check",
          "-c", constraints, "-r", comfy / "requirements.txt"], deadline,
         label="install pinned runtime dependencies")
    _check_versions(python, pinned, deadline)
    # Child has access to Kaggle secrets; no credential is passed in argv/env.
    child = [sys.executable, "-m", "creator_studio.kaggle_ltx25_restore", "_download"]
    if weight_cache is not None:
        child += [str(mounted)]
    _run(child, deadline, label="restore and verify approved weights", cwd=worker.REPO)
    if _check_weights(weights):
        raise ValueError("Incomplete weight recovery")
    for name in WEIGHT_SIZES:
        src, dst = weights / name, comfy / "models" / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not dst.exists() and not dst.is_symlink():
            dst.symlink_to(src)
        if not dst.is_symlink() or dst.resolve() != src.resolve():
            raise ValueError("Unexpected existing model link")
    # Use the same runtime and flags as the demonstrated worker.
    _run([python, comfy / "main.py", "--help"], deadline, label="verify runtime CLI", cwd=comfy)
    if time.monotonic() >= deadline:
        raise TimeoutError("Cold setup exceeded allowance")
    return {**evidence, "model_revision":ltx.PROFILE["model_revision"],
            "comfy_revision":ltx.PROFILE["comfy_revision"],
            "verified_weight_count":len(WEIGHT_SIZES), "weight_source":"mounted_cache_staged_local" if weight_cache is not None else "cold_or_local", "setup_elapsed_seconds":round(time.monotonic()-started,3),
            "budget":p, "rendered":False, "runtime_path":str(comfy),
            "python_path":str(python), "quota_debit_verified":False}


def main():
    # Internal child entrypoint is inaccessible outside the observed Kaggle base.
    if sys.argv[1:2] == ["_download"] and len(sys.argv) in (2, 3):
        if not Path("/kaggle/working").is_dir() or sys.version_info[:2] != (3,13):
            raise SystemExit("Kaggle-only weight recovery")
        if len(sys.argv) == 3:
            _stage_mounted_weights(_mounted_cache(sys.argv[2]), WEIGHT_ROOT)
        else:
            _download_weights(WEIGHT_ROOT)
        return
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("bundle", type=Path)
    p.add_argument("--restore", action="store_true", required=True)
    p.add_argument("--code-sha", required=True)
    p.add_argument("--session-started", type=float, required=True)
    p.add_argument("--quota-observed-at", type=float, required=True)
    p.add_argument("--remaining-seconds", type=int, required=True)
    p.add_argument("--setup-seconds", type=int, required=True)
    p.add_argument("--weight-cache", type=Path, help="Existing authorized Kaggle input; no upload or download fallback")
    a = p.parse_args()
    print(json.dumps(restore(a.bundle, code_sha=a.code_sha, session_started=a.session_started,
          quota_observed_at=a.quota_observed_at, remaining_seconds=a.remaining_seconds,
          setup_seconds=a.setup_seconds, weight_cache=a.weight_cache), indent=2))


if __name__ == "__main__":
    main()
