"""Official Lightricks ZeroGPU Space experimental evaluation adapter.

Default operations only inspect or plan. The Diffusers Space is NOT the
approved ComfyUI LTX profile; do not admit its outputs into the production
router until a distinct profile has been qualified. Never purchase credits.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import time
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import URLError
import uuid

ORIGIN = "https://lightricks-ltx-2-5.hf.space"
SPACE = "Lightricks/LTX-2.5"
PROFILE = "ltx25-hf-diffusers-xlarge-experimental-v1"
ENDPOINT = "run"
NAMES = ("prompt", "image_path", "height", "width", "duration_s", "seed",
         "decoder", "auto_len", "randomize_seed", "do_enhance")
MAX_JSON = 2*1024*1024
MAX_IMAGE = 12*1024*1024
FREE_QUOTA_MAX = 300
FRESH_SECONDS = 300
EVENT = re.compile(r"[A-Za-z0-9_-]{8,128}")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError("Unexpected Space redirect")


class Transport:
    def __init__(self, token):
        if not isinstance(token,str) or not token.startswith("hf_") or any(c.isspace() for c in token):
            raise ValueError("Provide an authorized HF token in the environment, not on the command line")
        self.token = token
        self.opener = build_opener(NoRedirect())

    def request(self, path, body=None, content_type="application/json", timeout=30):
        # No caller-supplied host, credentials in URL, redirects, or model APIs.
        if not (path in ("/gradio_api/info", "/gradio_api/upload",
                         "/gradio_api/call/v2/run")
                or re.fullmatch(r"/gradio_api/call/run/[A-Za-z0-9_-]{8,128}",path)):
            raise ValueError("Unexpected Space path")
        req = Request(ORIGIN+path,data=body,headers={
            "X-HF-Authorization":"Bearer "+self.token,
            "Content-Type":content_type,"Accept":"application/json, text/event-stream"})
        try:
            with self.opener.open(req,timeout=timeout) as response:
                data = response.read(MAX_JSON+1)
        except (URLError,TimeoutError,OSError):
            raise RuntimeError("Space request failed or timed out; inspect exact attempt before any retry") from None
        if len(data)>MAX_JSON:
            raise ValueError("Oversized Space response")
        return data


def schema_fingerprint(info):
    if not isinstance(info,dict):
        raise ValueError("Invalid Space API schema")
    endpoint = info.get("named_endpoints",{}).get("/run")
    if not isinstance(endpoint,dict):
        raise ValueError("Expected /run endpoint is not exposed")
    params=endpoint.get("parameters")
    returns=endpoint.get("returns")
    if (not isinstance(params,list) or tuple(p.get("parameter_name") for p in params)!=NAMES
            or not isinstance(returns,list) or len(returns)!=4):
        raise ValueError("Space API contract changed; do not submit")
    return hashlib.sha256(json.dumps(endpoint,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def probe(transport):
    fingerprint = schema_fingerprint(json.loads(transport.request("/gradio_api/info")))
    return {"space":SPACE,"schema_sha256":fingerprint,"profile":PROFILE,
            "production_eligible":False,"gpu_allocated":False}


def plan(bundle):
    from .ltx25_story import load_bundle, PROFILE as NATIVE
    job=load_bundle(Path(bundle))
    # Experimental initial-anchor benchmark only; continuity-dependent production
    # clips require a qualified profile and independently reviewed predecessor.
    if job["predecessor"] is not None:
        raise ValueError("Benchmark accepts only an initial anchor")
    width,height,frames=NATIVE["width"],NATIVE["height"],NATIVE["frames"]
    if (width,height,frames,NATIVE["fps"])!=(1280,768,49,24):
        raise ValueError("Unsupported source profile geometry")
    if type(job["seed"]) is not int or not 0<=job["seed"]<2**31:
        raise ValueError("Seed outside Space contract")
    # Source Space's observed xlarge duration formula, plus a conservative
    # 30 quota-second buffer. Reservation is an estimate, not a live quota check.
    gpu_duration=int(min(400,max(60,30+width*height*frames/1_500_000+8)))
    quota=2*gpu_duration+30
    anchor=Path(bundle)/(job["anchor_sha256"]+".png")
    return {"space":SPACE,"profile":PROFILE,"production_eligible":False,
            "source_profile":job["profile"],"job_sha256":job["job_sha256"],
            "anchor_sha256":job["anchor_sha256"],"anchor":str(anchor),
            "estimated_gpu_duration":gpu_duration,"required_quota_seconds":quota,
            "parameters":{"prompt":job["prompt"],"height":height,"width":width,
                          "duration_s":2.0,"seed":job["seed"],"decoder":"conv",
                          "auto_len":False,"randomize_seed":False,"do_enhance":False}}


def validate_quota(plan, observation, now):
    """Trusted account observation from operator; no inferred balance."""
    remaining=observation.get("remaining_seconds")
    observed=observation.get("observed_at")
    if (observation.get("account_tier")!="free"
            or observation.get("zero_out_of_pocket_verified") is not True
            or observation.get("evaluation_permitted") is not True
            or not isinstance(observation.get("evidence"),str)
            or not observation["evidence"].strip()
            or type(remaining) is not int or not 0<=remaining<=FREE_QUOTA_MAX
            or type(observed) not in (float,int) or not 0<=now-observed<=FRESH_SECONDS
            or remaining<plan["required_quota_seconds"]):
        raise ValueError("Hold: current confirmed free quota, permitted evaluation and no-billing evidence required")


def _write(path, obj):
    tmp=path.with_name(path.name+".tmp")
    with tmp.open("x") as f:
        json.dump(obj,f,indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp,path)


def _upload(transport, anchor, expected_sha):
    if anchor.is_symlink() or not anchor.is_file() or anchor.stat().st_size>MAX_IMAGE:
        raise ValueError("Unexpected anchor file")
    data=anchor.read_bytes()
    if hashlib.sha256(data).hexdigest()!=expected_sha:
        raise ValueError("Anchor bytes changed")
    boundary="creator-"+uuid.uuid4().hex
    body=(f"--{boundary}\r\nContent-Disposition: form-data; name=\"files\"; filename=\"anchor.png\"\r\n"
          "Content-Type: image/png\r\n\r\n").encode()+data+f"\r\n--{boundary}--\r\n".encode()
    result=json.loads(transport.request("/gradio_api/upload",body,"multipart/form-data; boundary="+boundary))
    if (not isinstance(result,list) or len(result)!=1 or not isinstance(result[0],str)
            or not result[0].startswith("/") or len(result[0])>2048):
        raise ValueError("Unexpected upload receipt; no render submitted")
    return {"path":result[0],"meta":{"_type":"gradio.FileData"},"orig_name":"anchor.png"}


def submit_evaluation(bundle, ledger_root, observation, transport, *, confirm_upload=False):
    """One explicitly authorized free-tier evaluation, never production routing."""
    if confirm_upload is not True:
        raise ValueError("Explicit approval to send benchmark image and prompt required")
    p=plan(bundle)
    validate_quota(p,observation,time.time())
    schema=probe(transport)
    validate_quota(p,observation,time.time())
    root=Path(ledger_root)
    root.mkdir(mode=0o700,exist_ok=True)
    # Same source bundle cannot be automatically resubmitted, even after a crash.
    attempt=root/p["job_sha256"]
    attempt.mkdir(mode=0o700,exist_ok=False)
    receipt=attempt/"receipt.json"
    state={"job_sha256":p["job_sha256"],"profile":PROFILE,"space":SPACE,
           "schema_sha256":schema["schema_sha256"],"status":"uploading",
           "required_quota_seconds":p["required_quota_seconds"],"production_eligible":False}
    _write(receipt,state)
    try:
        image=_upload(transport,Path(p["anchor"]),p["anchor_sha256"])
        validate_quota(p,observation,time.time())
        state["status"]="submission_unknown"
        _write(receipt,state)  # persisted BEFORE the one non-idempotent request
        params={**p["parameters"],"image_path":image}
        result=json.loads(transport.request("/gradio_api/call/v2/run",
                                            json.dumps(params).encode()))
        event=result.get("event_id") if isinstance(result,dict) else None
        if not isinstance(event,str) or not EVENT.fullmatch(event):
            raise ValueError("No verified event id; hold for reconciliation")
        state.update(status="submitted",event_id=event)
        _write(receipt,state)
        return state
    except BaseException:
        # Upload failure or ambiguous submission is deliberately non-retryable.
        raise


def read_event(receipt,transport):
    """Read the exact persisted event; no resubmission or acceptance."""
    receipt=Path(receipt)
    state=json.loads(receipt.read_text())
    event=state.get("event_id")
    if (state.get("profile")!=PROFILE or state.get("space")!=SPACE
            or state.get("status")!="submitted" or not isinstance(event,str)
            or not EVENT.fullmatch(event)):
        raise ValueError("No exact submitted event to poll")
    raw=transport.request("/gradio_api/call/run/"+event,timeout=45).decode()
    # SSE terminal complete/error only. Timeout or unfamiliar response never
    # constitutes proof of cancellation. No remote media fetched or approved.
    for chunk in raw.replace("\r\n","\n").split("\n\n"):
        lines=chunk.splitlines()
        event_kind=next((s[6:].strip() for s in lines if s.startswith("event:")),None)
        if event_kind in ("complete","error"):
            data="\n".join(s[5:].lstrip() for s in lines if s.startswith("data:"))
            result=json.loads(data) if data else None
            state.update(status="result_unverified" if event_kind=="complete" else "terminal_error_unreconciled",
                         result=result)
            _write(receipt,state)
            return state
    return {"status":"pending_or_unknown","event_id":event}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="mode",required=True)
    sub.add_parser("probe",help="Read-only API schema check")
    p=sub.add_parser("plan",help="Local, no-network quota estimate")
    p.add_argument("bundle",type=Path)
    args=parser.parse_args()
    result=plan(args.bundle) if args.mode=="plan" else probe(Transport(os.environ.get("HF_TOKEN")))
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    main()
