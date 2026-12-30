"""Opt-in private Kaggle CLI adapter; default CLI operations are local only.

One immutable notebook per ledger attempt. No retries, public uploads, paid
accelerators, credential acquisition or unverified clip acceptance.
"""
import argparse
import base64
import csv
import io
from contextlib import contextmanager
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

from . import (generative_shot as worker, kaggle_ltx25 as runtime,
               ltx25_story as ltx, ltx25_production as production,
               ltx25_intake as intake, ltx25_ledger as jobs,
               kaggle_ltx25_restore as restore)

REPOSITORY = "https://github.com/dbhack-2026/creator-studio-ai.git"
ACCELERATOR = "NvidiaTeslaT4"
MAX_EMBEDDED = 4 * 1024 * 1024
# Leave headroom below Kaggle's reported 1 MB committed-source limit.
MAX_SOURCE_BYTES = 750_000
SETUP_SECONDS = restore.MIN_RESTORE_SECONDS
STATUS = {"QUEUED":"queued","RUNNING":"running","COMPLETE":"succeeded",
          "ERROR":"failed","CANCELLED":"cancelled","CANCELED":"cancelled","CANCEL_ACKNOWLEDGED":"cancelled"}


def _validate_config(owner, code_sha, cache_dataset, cache_mount):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,49}", owner):
        raise ValueError("Expected explicit Kaggle account name")
    if not re.fullmatch(r"[0-9a-f]{40}", code_sha):
        raise ValueError("Expected reviewed full GitHub SHA")
    if not re.fullmatch(re.escape(owner)+r"/[a-z0-9][a-z0-9_-]{0,95}", cache_dataset):
        raise ValueError("Use an existing authorized owner-controlled weight cache dataset")
    if not re.fullmatch(r"/kaggle/input/[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*", cache_mount):
        raise ValueError("Expected an explicit Kaggle input mount path")


def _metadata(owner, attempt_id, dataset, bundle_dataset=None):
    slug = "creator-shot-"+attempt_id
    return {"id":owner+"/"+slug,"title":"Creator Shot "+attempt_id,
            "code_file":"worker.py","language":"python","kernel_type":"script",
            "is_private":"true","enable_gpu":"true","enable_internet":"true",
            "machine_shape":ACCELERATOR,"dataset_sources":list(dict.fromkeys([dataset]+([bundle_dataset] if bundle_dataset else []))),
            "competition_sources":[],"kernel_sources":[],"model_sources":[]}


def _bundle_payload(bundle):
    job = ltx.load_bundle(bundle)
    files = {}
    total = 0
    for name in ("job.json","graph.json",job["anchor_sha256"]+".png"):
        p = bundle/name
        if p.is_symlink() or not p.is_file():
            raise ValueError("Unsafe bundle member")
        total += p.stat().st_size
        if total>MAX_EMBEDDED:
            raise ValueError("Bundle exceeds private inline transport limit; do not launch")
        files[name]=base64.b64encode(p.read_bytes()).decode("ascii")
    return job,files


def _mounted_manifest(files):
    return {name:{"size":len(data),"sha256":hashlib.sha256(data).hexdigest()}
            for name,encoded in files.items()
            for data in [base64.b64decode(encoded,validate=True)]}


def _script(config, files):
    # All dynamic values serialized as literals; no shell or arbitrary commands.
    return """import base64, hashlib, json, math, os, subprocess, sys, time
from pathlib import Path
CONFIG = """+repr(config)+"""
FILES = """+repr(files)+"""
# Prior quota observation is a conservative *earliest possible* allocation time.
# Charge queue time too: never assume a fresh quota on notebook start.
quota = CONFIG['quota']
start = quota['observed_at']
deadline = min(start + 1800, CONFIG['submitted_at'] + CONFIG['timeout_seconds'],
               start + quota['free_seconds'])
def remaining():
    return math.floor(deadline-time.time())
def run(args, timeout):
    budget = min(timeout, remaining()-120)
    if budget <= 0:
        raise RuntimeError('Reserved exit time reached; stop without retry')
    subprocess.run([str(x) for x in args], check=True, timeout=budget,
                   cwd=checkout, env=env)
if remaining() < CONFIG['required_seconds']:
    raise RuntimeError('Queue or setup delay exhausted free budget; no render')
env = dict(os.environ, CREATOR_CLOUD='0', PYTHONDONTWRITEBYTECODE='1')
env.pop('PYTHONPATH', None)
checkout = Path('/tmp') / ('creator-pinned-'+CONFIG['code_sha'])
checkout.mkdir(mode=0o700, exist_ok=False)
run(['git','init','-q'], 15)
run(['git','fetch','--depth=1',CONFIG['repo'],CONFIG['code_sha']], 120)
run(['git','checkout','--detach','FETCH_HEAD'], 30)
bundle = Path('/tmp') / ('creator-input-'+CONFIG['job_sha'])
bundle.mkdir(mode=0o700, exist_ok=False)
if CONFIG.get('bundle_mount'):
    source = Path(CONFIG['bundle_mount'])
    if not source.is_dir() or source.resolve()!=source:
        raise RuntimeError('Approved private input mount unavailable')
    for name, entry in FILES.items():
        p = source/name
        if not p.is_file() or p.resolve()!=p or p.stat().st_size!=entry['size']:
            raise RuntimeError('Mounted input missing or wrong size')
        data = p.read_bytes()
        if hashlib.sha256(data).hexdigest()!=entry['sha256']:
            raise RuntimeError('Mounted input hash mismatch')
        (bundle/name).write_bytes(data)
else:
    for name, data in FILES.items():
        (bundle/name).write_bytes(base64.b64decode(data, validate=True))
sys.path.insert(0,str(checkout))
os.environ['CREATOR_CLOUD']='0'
os.environ['PYTHONDONTWRITEBYTECODE']='1'
from creator_studio import kaggle_ltx25 as worker, ltx25_story as ltx
worker.inspect_bundle(bundle, CONFIG['code_sha'])
if ltx.load_bundle(bundle)['job_sha256'] != CONFIG['job_sha']:
    raise RuntimeError('Bundle mismatch')
# Recheck after the pinned checkout and bundle validation, before setup.
if remaining() < CONFIG['required_seconds']:
    raise RuntimeError('Checkout consumed cold setup/render reserve; no render')
# Reuse exact approved runtime and mounted cache; no fallback weight downloads.
run([sys.executable,'-m','creator_studio.kaggle_ltx25_restore',bundle,
     '--restore','--code-sha',CONFIG['code_sha'],'--session-started',str(start),
     '--quota-observed-at',str(quota['observed_at']),
     '--remaining-seconds',str(min(quota['free_seconds'],
                            math.floor(deadline-quota['observed_at']))),
     '--setup-seconds',str(CONFIG['setup_seconds']),
     '--weight-cache',CONFIG['cache_mount']], CONFIG['setup_seconds']+10)
runtime = Path('/tmp/creator-ltx25-runtime')
dest = Path('/kaggle/working') / ('creator-shot-'+CONFIG['job_sha'])
run([runtime/'venv_no_ensurepip/bin/python','-m','creator_studio.kaggle_ltx25',
     'execute',bundle,runtime/'ComfyUI','--code-sha',CONFIG['code_sha'],
     '--model-revision',ltx.PROFILE['model_revision'],'--session-started',str(start),
     '--remaining-seconds',str(remaining()),'--destination',dest], CONFIG['timeout_seconds'])
# The provider receipt stays independent; add an attempt-bound marker only after success.
(dest/'attempt.json').write_text(json.dumps({'attempt_id':CONFIG['attempt_id'],
    'job_sha':CONFIG['job_sha'],'code_sha':CONFIG['code_sha']}))
"""


class ProviderError(RuntimeError):
    """Fixed, non-secret diagnostic; raw CLI output never exits this boundary."""
    def __init__(self, category):
        self.category=category
        super().__init__("Kaggle CLI request unsuccessful or ambiguous: "+category)


def _failure_category(stdout,stderr):
    # Categorize known signatures without retaining the provider's response.
    msg=(stdout+"\n"+stderr)[:131072].lower()
    if "kernel source must be less than" in msg or "source too large" in msg:
        return "SOURCE_LIMIT"
    if re.search(r"\b(?:http(?: error)?|status(?: code)?)[ :]+413\b|\b413 client error\b",msg):
        return "SOURCE_LIMIT"
    for code,category in ((400,"BAD_REQUEST"),(401,"AUTHENTICATION"),(403,"ACCESS_DENIED"),
                          (404,"NOT_FOUND"),(409,"CONFLICT"),(429,"RATE_LIMIT")):
        if re.search(r"\b(?:http(?: error)?|status(?: code)?)[ :]+"+str(code)+r"\b|\b"+str(code)+r" client error\b",msg):
            return category
    return "PROVIDER_ERROR"


class CLI:
    """Use an already authenticated official Kaggle CLI, never log its output."""
    def call(self, *args, timeout=60):
        return self._call("kernels",*args,timeout=timeout)

    def _call(self, group, *args, timeout=60):
        executable = shutil.which("kaggle")
        if not executable:
            raise RuntimeError("Official Kaggle CLI is not installed")
        try:
            result = subprocess.run([executable,group,*args],capture_output=True,
                                    text=True,timeout=timeout,check=False)
        except subprocess.TimeoutExpired:
            raise ProviderError("TIMEOUT") from None
        if result.returncode:
            raise ProviderError(_failure_category(result.stdout,result.stderr))
        if len(result.stdout)>65536:
            raise ProviderError("OUTPUT_LIMIT")
        return result.stdout

    def cache_preflight(self, dataset, mount):
        return self._inventory(dataset,mount,restore.WEIGHT_SIZES)

    def bundle_preflight(self, dataset, mount, files):
        return self._inventory(dataset,mount,{name:entry["size"] for name,entry in files.items()})

    def _inventory(self, dataset, mount, sizes):
        # Metadata only; the worker independently verifies the byte hashes.
        slug=dataset.split("/")[-1]
        parts=Path(mount).parts
        if parts.count(slug)!=1:
            raise ValueError("Cache mount must identify the selected dataset slug")
        prefix="/".join(parts[parts.index(slug)+1:])
        expected={prefix+"/"+name if prefix else name: size
                  for name,size in sizes.items()}
        out=self._call("datasets","files",dataset,"--csv","--page-size","200")
        # Observed official Kaggle CLI 2.2.6 CSV: name,size,creationDate,
        # where size is an exact integer byte count (not a humanized string).
        # CLI 2.0.2 emits its upgrade notice on stdout before the CSV.
        # Strip only the exact observed version-warning shape, once, at the
        # beginning. Other preambles and malformed data must still fail closed.
        out=self._without_notice(out)
        rows=csv.DictReader(io.StringIO(out),strict=True)
        if (not rows.fieldnames or not {"name","size"} <= set(rows.fieldnames)
                or len(set(rows.fieldnames)) != len(rows.fieldnames)):
            raise RuntimeError("Unrecognized Kaggle file listing; do not allocate GPU")
        inventory={}
        for row in rows:
            if None in row or any(value is None for value in row.values()):
                raise ValueError("Malformed model cache inventory; no GPU allocation")
            name=row["name"]
            if name not in expected:
                continue
            if name in inventory:
                raise ValueError("Incomplete or ambiguous model cache inventory; no GPU allocation")
            size=row["size"]
            if not re.fullmatch(r"[0-9]{1,20}",size) or int(size)!=expected[name]:
                raise ValueError("Model cache file size mismatch; no GPU allocation")
            inventory[name]=int(size)
        if inventory.keys()!=expected.keys():
            raise ValueError("Incomplete or ambiguous model cache inventory; no GPU allocation")
        return {"action":"CACHE_INVENTORY_FOUND","expected_files":len(expected),
                "reported_bytes":sum(inventory.values()),"reported_sizes_verified":True,
                "bytes_verified":False,"gpu_started":False}

    def push(self, path, seconds):
        out=self.call("push","-p",str(path),"--timeout",str(seconds),
                      "--accelerator",ACCELERATOR,timeout=120)
        if not re.search(r"\bKernel version 1 successfully pushed\b",out):
            raise ProviderError("ACK_UNRECOGNIZED")

    @staticmethod
    def _without_notice(out):
        return re.sub(
            r"\AWarning: Looks like you're using an outdated `kaggle` version "
            r"\(installed: [0-9]+(?:\.[0-9]+){1,3}\), please consider upgrading "
            r"to the latest version \([0-9]+(?:\.[0-9]+){1,3}\)\r?\n",
            "",out,count=1)

    def status(self, ref):
        out=self._without_notice(self.call("status",ref))
        match=re.search(r'^'+re.escape(ref)+r' has status "(?:KernelWorkerStatus\.)?([A-Z_]+)"\s*$',out.strip())
        return STATUS.get(match.group(1),"unknown") if match else "unknown"

    def download(self, ref, path, job_sha):
        pattern=r"^creator-shot-"+job_sha+r"/(?:clip\.mp4|render-receipt\.json|attempt\.json)$"
        self.call("output",ref,"-p",str(path),"--file-pattern",pattern,timeout=120)


class Adapter:
    def __init__(self, ledger, cli=None):
        self.ledger=ledger
        self.cli=cli if cli is not None else CLI()
        self.root=ledger.root/"kaggle-adapter"
        self.root.mkdir(mode=0o700,exist_ok=True)
        if self.root.resolve()!=self.root or self.root.stat().st_mode & 0o077:
            raise ValueError("Unsafe adapter directory")

    @contextmanager
    def _lock(self):
        fd=os.open(self.root/"lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
        try:
            fcntl.flock(fd,fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)

    def _manifest(self, attempt):
        path=self.root/attempt["id"]/"manifest.json"
        m=worker._json(path)
        if (m["attempt_id"]!=attempt["id"] or m["job_sha"]!=attempt["job_sha"]
                or m["ref"]!=m["owner"]+"/creator-shot-"+attempt["id"]+"/1"):
            raise ValueError("Manifest not bound to attempt")
        _validate_config(m["owner"],m["code_sha"],m["cache_dataset"],m["cache_mount"])
        if m.get("bundle_dataset") or m.get("bundle_mount"):
            _validate_config(m["owner"],m["code_sha"],m["bundle_dataset"],m["bundle_mount"])
        return m

    def submit(self, project_id, bundle, *, owner, code_sha, cache_dataset, cache_mount,
               quota, opening_approved=False, authorized=False, bundle_dataset=None, bundle_mount=None, retry_cancelled=None, max_project_seconds=None, authorization_expires_at=None):
        if authorized is not True:
            raise ValueError("Explicit private free-only provider authorization required")
        _validate_config(owner,code_sha,cache_dataset,cache_mount)
        if bool(bundle_dataset)!=bool(bundle_mount):
            raise ValueError("Provide both private input dataset and mount")
        if bundle_dataset:
            _validate_config(owner,code_sha,bundle_dataset,bundle_mount)
        if isinstance(self.cli,CLI) and not shutil.which("kaggle"):
            raise RuntimeError("Install and authenticate the official Kaggle CLI before reservation")
        with self._lock():
            # A read-only cache inventory probe must succeed before reservation.
            # It is not permission to render: quota and full hash checks remain.
            self.cli.cache_preflight(cache_dataset,cache_mount)
            job,files=_bundle_payload(self.ledger._path(bundle))
            if bundle_dataset:
                files=_mounted_manifest(files)
                self.cli.bundle_preflight(bundle_dataset,bundle_mount,files)
            # Reject oversized source BEFORE reserving an attempt. The manifest
            # below adds only bounded metadata; final exact source is checked too.
            if len(_script({"bundle_mount":bundle_mount},files).encode("utf-8"))+8192>MAX_SOURCE_BYTES:
                return {"action":"HOLD_SOURCE_TOO_LARGE","new_intent":False,"gpu_started":False}
            result=self.ledger.reserve(project_id,bundle,quota=quota,
                                       opening_keyframe_approved=opening_approved,retry_cancelled=retry_cancelled,
                                       max_project_seconds=max_project_seconds,
                                       authorization_expires_at=authorization_expires_at)
            if not result["new_intent"]:
                return result
            a=result["attempt"]
            if job["job_sha256"]!=a["job_sha"]:
                raise ValueError("Bundle changed between inspection and reservation")
            path=self.root/a["id"]
            path.mkdir(mode=0o700)
            now=time.time()
            required=production.plan_story(self._story(project_id),free_seconds=0)["cold_allocation_seconds_per_shot"]
            seconds=math.floor(min(runtime.MAX_SESSION_SECONDS,quota["free_seconds"])-(now-quota["observed_at"]))
            if not 0<=now-quota["observed_at"]<=300 or seconds<required:
                # No push took place; durable intent requires explicit reconciliation.
                return {"action":"HOLD_QUOTA_CHANGED","attempt_id":a["id"]}
            m={"attempt_id":a["id"],"job_sha":a["job_sha"],"owner":owner,
               "ref":owner+"/creator-shot-"+a["id"]+"/1","code_sha":code_sha,
               "cache_dataset":cache_dataset,"cache_mount":cache_mount,
               "repo":REPOSITORY,"quota":quota,"submitted_at":now,
               "timeout_seconds":seconds,"required_seconds":required,"setup_seconds":SETUP_SECONDS,
               "bundle_dataset":bundle_dataset,"bundle_mount":bundle_mount}
            # Write and sync the binding before the sole provider dispatch.
            stage=path/"kernel";stage.mkdir(mode=0o700)
            source=_script(m,files)
            if len(source.encode("utf-8"))>MAX_SOURCE_BYTES:
                return {"action":"HOLD_SOURCE_TOO_LARGE","attempt_id":a["id"],"gpu_started":False}
            (stage/"kernel-metadata.json").write_text(json.dumps(_metadata(owner,a["id"],cache_dataset,bundle_dataset)))
            (stage/"worker.py").write_text(source)
            (path/"manifest.json").write_text(json.dumps(m))
            for p in (stage/"kernel-metadata.json",stage/"worker.py",path/"manifest.json",stage,path,self.root):
                fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW)
                try: os.fsync(fd)
                finally: os.close(fd)
            if time.time()-now>5 or time.time()-quota["observed_at"]>300:
                return {"action":"HOLD_QUOTA_CHANGED","attempt_id":a["id"]}
            if authorization_expires_at is not None and time.time() >= authorization_expires_at:
                return {"action":"HOLD_EXPIRED_PROJECT_AUTHORIZATION","attempt_id":a["id"],"gpu_started":False}
            # Bind the deterministic version before dispatch; even a lost ack can
            # be polled. Never treat a missing notebook or error as safe to retry.
            self.ledger.observe(a["id"],state="unknown",provider_id=m["ref"],
                                evidence="Private version-one submission intent; acknowledgement pending")
            try:
                if (json.loads((stage/"kernel-metadata.json").read_text())!=_metadata(owner,a["id"],cache_dataset,bundle_dataset)
                        or (stage/"worker.py").read_text()!=_script(m,files)):
                    raise ValueError("Private submission files changed")
                self.cli.push(stage,seconds)
            except Exception as exc:
                diagnostic=exc.category if isinstance(exc,ProviderError) else "SUBMISSION_UNKNOWN"
                return {"action":"RECONCILE_SUBMISSION","attempt_id":a["id"],
                        "provider_id":m["ref"],"diagnostic":diagnostic}
            self.ledger.observe(a["id"],state="queued",provider_id=m["ref"],
                                evidence="Kaggle CLI acknowledged first notebook version")
            return {"action":"MONITOR","attempt_id":a["id"],"provider_id":m["ref"]}

    def _story(self, project_id):
        with self.ledger._transaction() as db:
            return self.ledger._project(db,project_id)

    def _attempt(self, attempt_id):
        if not re.fullmatch(r"[0-9a-f]{32}",attempt_id):
            raise ValueError("Invalid attempt ID")
        with self.ledger._transaction() as db:
            return self.ledger._view(self.ledger._attempt(db,attempt_id))

    def poll(self, attempt_id, *, authorized=False):
        if authorized is not True:
            raise ValueError("Explicit provider authorization required")
        with self._lock():
            a=self._attempt(attempt_id)
            if a["state"] in ("accepted","closed","rejected","failed","succeeded"):
                return a
            m=self._manifest(a)
            if a["provider_id"]!=m["ref"]:
                raise ValueError("No durable dispatch binding; reconcile the intent locally")
            try:
                state=self.cli.status(m["ref"])
            except Exception:
                state="unknown"
            if state=="unknown" or state not in STATUS.values():
                # No confirmation is not completion (or permission to resend).
                state="unknown"
            if state=="queued" and a["state"]=="running":
                state="unknown"
            return self.ledger.observe(attempt_id,state="failed" if state=="cancelled" else state,provider_id=m["ref"],
                                       evidence="Kaggle CLI status: "+state)

    def retrieve(self, attempt_id, *, authorized=False):
        if authorized is not True:
            raise ValueError("Explicit private retrieval authorization required")
        with self._lock():
            a=self._attempt(attempt_id)
            if a["state"]!="succeeded":
                raise ValueError("Only a reconciled successful attempt can be retrieved")
            m=self._manifest(a)
            bundle=self.ledger._path(a["bundle"])
            story=self._story(a["project_id"])
            direction=production.plan_story(story,free_seconds=0)["chapters"][a["chapter"]]["direction"]
            receipt=self.root/attempt_id/"intake.json"
            if receipt.exists():
                intake._result_for(direction,bundle,receipt)
                return {"action":"AWAIT_REVIEW","receipt":str(receipt.relative_to(self.ledger.root))}
            with tempfile.TemporaryDirectory(dir=self.root/attempt_id) as tmp:
                path=Path(tmp)
                self.cli.download(m["ref"],path,a["job_sha"])
                out=path/("creator-shot-"+a["job_sha"])
                if out.resolve()!=out or not out.is_dir():
                    raise ValueError("Missing exact worker output")
                marker=worker._json(out/"attempt.json")
                if marker!={k:m[k] for k in ("attempt_id","job_sha","code_sha")}:
                    raise ValueError("Output does not belong to reserved attempt")
                intake.import_worker_result(direction,bundle,out,m["code_sha"],receipt)
            return {"action":"AWAIT_REVIEW","receipt":str(receipt.relative_to(self.ledger.root))}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",required=True)
    sub=p.add_subparsers(dest="command",required=True)
    s=sub.add_parser("submit")
    s.add_argument("project_id");s.add_argument("bundle")
    for name in ("owner","code-sha","cache-dataset","cache-mount","quota"):
        s.add_argument("--"+name,required=True)
    s.add_argument("--retry-cancelled",metavar="ATTEMPT_ID",help="Retry once after confirmed queue cancellation and explicit ledger closure")
    s.add_argument("--opening-approved",action="store_true")
    s.add_argument("--bundle-dataset",help="Existing private owner-controlled input dataset")
    s.add_argument("--bundle-mount",help="Exact mounted directory containing the three approved bundle files")
    pre=sub.add_parser("preflight")
    for name in ("owner","code-sha","cache-dataset","cache-mount"):
        pre.add_argument("--"+name,required=True)
    pre.add_argument("--bundle-dir",help="Existing local approved bundle for read-only transport preflight")
    pre.add_argument("--bundle-dataset")
    pre.add_argument("--bundle-mount")
    for name in ("poll","retrieve"):
        sub.add_parser(name).add_argument("attempt_id")
    for parser in sub.choices.values():
        parser.add_argument("--authorized",action="store_true",help="Explicit opt-in to private provider operation")
    a=p.parse_args()
    if a.command=="preflight":
        worker._local()
        if not a.authorized:
            raise ValueError("Explicit read-only provider authorization required")
        _validate_config(a.owner,a.code_sha,a.cache_dataset,a.cache_mount)
        cli=CLI()
        result=cli.cache_preflight(a.cache_dataset,a.cache_mount)
        if any((a.bundle_dir,a.bundle_dataset,a.bundle_mount)):
            if not all((a.bundle_dir,a.bundle_dataset,a.bundle_mount)):
                raise ValueError("Provide all three input preflight arguments")
            _validate_config(a.owner,a.code_sha,a.bundle_dataset,a.bundle_mount)
            job,files=_bundle_payload(Path(a.bundle_dir))
            files=_mounted_manifest(files)
            inventory=cli.bundle_preflight(a.bundle_dataset,a.bundle_mount,files)
            result["input_transport"]={"job_sha":job["job_sha256"],
                 "source_upper_bound":len(_script({"bundle_mount":a.bundle_mount},files).encode("utf-8"))+8192,
                 "reported_sizes_verified":inventory["reported_sizes_verified"],
                 "bytes_verified":False}
        print(json.dumps(result,indent=2))
        return
    adapter=Adapter(jobs.Ledger(a.root))
    if a.command=="submit":
        result=adapter.submit(a.project_id,a.bundle,owner=a.owner,code_sha=a.code_sha,
                              cache_dataset=a.cache_dataset,cache_mount=a.cache_mount,
                              quota=jobs._read_json(a.quota,4096),
                              opening_approved=a.opening_approved,authorized=a.authorized,
                              bundle_dataset=a.bundle_dataset,bundle_mount=a.bundle_mount,retry_cancelled=a.retry_cancelled)
    else:
        result=getattr(adapter,a.command)(a.attempt_id,authorized=a.authorized)
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    main()
