"""Durable local ChatGPT/director handoff; no hidden model/API or publishing."""
from contextlib import contextmanager
import base64
import fcntl
import os
import tempfile
import uuid
from pathlib import Path

from . import clips, scene_direction
from .engine import atomic_json, run, duration
from .limits import storage_check
from .scene_contract import _text

MAX_PROJECTS=8
MAX_REVIEW_BYTES=6*1024*1024
CHECKS=("relevance","purposeful_motion","edges","captions","narration","rights")

def _root():
    clips._local()
    root=os.getenv("CREATOR_ORCHESTRATOR_ROOT")
    if not root: raise ValueError("Set CREATOR_ORCHESTRATOR_ROOT to a private local directory")
    return clips._workspace(root)

def _write(path,state):
    if path.is_symlink() or path.with_suffix(".tmp").is_symlink():
        raise ValueError("Unsafe state path")
    atomic_json(path,state)

@contextmanager
def _project(project_id):
    root=_root()
    folder=clips._safe_child(root,project_id,clips._VERSION)
    if not folder.is_dir(): raise ValueError("Unknown project")
    path=folder/"state.json"
    lock=folder/"project.lock"
    fd=os.open(lock,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    with os.fdopen(fd,"r+b") as guard:
        try: fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as exc: raise ValueError("Project is busy; retry after current operation") from exc
        state=clips._load(path)
        if state.get("project_id")!=project_id or state.get("version")!=1:
            raise ValueError("Invalid project state")
        yield folder,path,state

def start(topic,format="vertical",resolution=1080):
    root=_root();topic=_text(topic,"topic",200)
    if format not in ("vertical","landscape") or type(resolution) is not int or resolution not in (360,720,1080):
        raise ValueError("Invalid project format or resolution")
    storage_check(root)
    # Serialize admission across concurrent starts.
    fd=os.open(root/"admission.lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"r+b") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if sum(p.is_dir() for p in root.iterdir())>=MAX_PROJECTS: raise ValueError("Project budget exhausted")
        project_id=uuid.uuid4().hex
        folder=root/project_id;folder.mkdir(mode=0o700)
        state={"version":1,"project_id":project_id,"topic":topic,"format":format,"resolution":resolution,
               "stage":"awaiting_direction","scenes":{},"published":False}
        _write(folder/"state.json",state)
    return {"project_id":project_id,"stage":state["stage"],"director_request":{
        "topic":topic,"format":format,"target_duration_seconds":[30,60],
        "task":"Research and verify facts externally, then submit a version-1 directed sequence with distinct scene IDs, narration, subject, action, setting, intent, visual beat, motion intent, seconds and shared style. Set motion_required=true for natural action or environmental motion; bind an actual authorized video shot, not an animated image. Use original assets or reviewed authorized material. No paid APIs or publishing.",
        "model_invoked":False}}

def direct(project_id,direction):
    with _project(project_id) as (_,path,s):
        if s["stage"]!="awaiting_direction": raise ValueError("Direction already submitted")
        d=scene_direction.prepare(direction)
        if d["format"]!=s["format"]: raise ValueError("Direction format mismatch")
        s.update(direction=d,stage="awaiting_assets",scenes={r["scene_id"]:{"status":"awaiting_assets","attempts":0} for r in d["scenes"]})
        _write(path,s)
        return scene_direction.requests(d)

def bind(project_id,bindings):
    with _project(project_id) as (_,path,s):
        if s["stage"]!="awaiting_assets": raise ValueError("Initial assets already bound")
        plan=scene_direction.compile(s["direction"],bindings)
        s.update(plan=plan,bindings=bindings,stage="clip_production")
        for row in s["scenes"].values():row["status"]="ready_to_render"
        _write(path,s)
        return _summary(s)

def _summary(s):
    return {k:s[k] for k in ("project_id","topic","format","resolution","stage","scenes","published")} | {
        "export":s.get("export"),"diagnostic":s.get("diagnostic"),"director_review":s.get("film_review"),"user_approval_required":True,
        "automatic_model_inference":False}

def status(project_id):
    with _project(project_id) as (_,_,s):return _summary(s)

def _scene(s,sid):
    if sid not in s["scenes"]:raise ValueError("Unknown scene")
    return s["scenes"][sid]

def render_next(project_id,scene_id):
    with _project(project_id) as (folder,path,s):
        if s["stage"]!="clip_production":raise ValueError("Project is not rendering clips")
        row=_scene(s,scene_id)
        if row["status"]!="ready_to_render":raise ValueError("Scene is not ready; do not rerender reviewed clips")
        resolution=s["resolution"];root=folder/"work"
        storage_check(_root())
        # Recover exact-input render after interruption between clip write and
        # project write. Never spend another version merely because state lagged.
        matching=[r for r in clips.clip_status(s["plan"],root,resolution)[scene_id] if r.get("matches_plan")]
        if matching:
            record=matching[-1]
            clip_folder,_=clips._checked(root,scene_id,record["version"])
            evaluation=clips._load(clip_folder/"evaluation.json")
        else:
            # Record admission before render so failed attempts are bounded, too.
            if row["attempts"]>=clips.MAX_VERSIONS:raise ValueError("Clip attempt budget exhausted")
            row["attempts"]+=1;_write(path,s)
            record=clips.render_clip(s["plan"],root,scene_id,resolution)
            evaluation=record["evaluation"]
        row.update(version=record["version"],video_sha256=record["video_sha256"],status=(
            "awaiting_review" if evaluation["status"]=="review_required" and record["media_request_fulfilled"] else "needs_revision"))
        row["technical_status"]=evaluation["status"]
        row["rendered_inputs"]=list(dict.fromkeys([*row.get("rendered_inputs",[]),record["input_sha256"]]))
        row.pop("evidence",None)
        _write(path,s)
        return {"scene_id":scene_id,**row,"evaluation":evaluation}

def _proxy(source,sha):
    if clips._sha(source)!=sha:raise ValueError("Review source changed")
    seconds=duration(source)
    # Full-duration review proxy with synchronized sound; not source-resolution
    # evidence. Rate and dimensions are bounded independently of source size.
    with tempfile.TemporaryDirectory() as temp:
        target=Path(temp)/"review.mp4"
        run(["ffmpeg","-v","error","-xerror","-i",str(source),"-map","0:v:0","-map","0:a:0",
             "-vf","scale=640:640:force_original_aspect_ratio=decrease:force_divisible_by=2",
             "-c:v","libx264","-preset","ultrafast","-b:v","210k","-maxrate","240k","-bufsize","480k",
             "-c:a","aac","-b:a","48k","-movflags","+faststart",str(target)],timeout=180)
        if target.stat().st_size>MAX_REVIEW_BYTES or abs(duration(target)-seconds)>.15:
            raise ValueError("Review proxy outside size or timing budget")
        digest=clips._sha(target)
        data=base64.b64encode(target.read_bytes()).decode("ascii")
    if clips._sha(source)!=sha:raise ValueError("Review source changed")
    return {"video_sha256":sha,"proxy_sha256":digest,"duration_seconds":seconds,
            "review_mp4_base64":data,"review_limit":"Downscaled actual exported audiovisual stream; inspect original for fine edges if uncertain."}

def _review_path(folder,s,scene_id):
    if scene_id is None:
        if s["stage"]!="awaiting_film_review":raise ValueError("No film awaiting review")
        e=s["export"]
        root=clips._safe_child(folder/"work"/"previews",e["export_id"],clips._VERSION)
        return root/"preview.mp4",e["video_sha256"],e
    row=_scene(s,scene_id)
    if s["stage"]!="clip_production" or row["status"]!="awaiting_review":raise ValueError("No clip awaiting review")
    clip_folder,record=clips._checked(folder/"work",scene_id,row["version"])
    if record["video_sha256"]!=row["video_sha256"]:raise ValueError("Clip digest mismatch")
    return clip_folder/"final.mp4",record["video_sha256"],row

def review_request(project_id,scene_id=None):
    with _project(project_id) as (folder,path,s):
        source,sha,row=_review_path(folder,s,scene_id)
        packet=_proxy(source,sha)
        row["evidence"]={"video_sha256":sha,"proxy_sha256":packet["proxy_sha256"]}
        _write(path,s)
        return {**packet,"project_id":project_id,"scene_id":scene_id,
                "checks":list(CHECKS)+(["continuity"] if scene_id is None else []),
                "narration":[r["narration"] for r in s["direction"]["scenes"] if scene_id is None or r["scene_id"]==scene_id],
                "instructions":"Inspect the actual audiovisual output (not just metadata). Report project_id, scene_id, origin, exact video and proxy SHA-256, checks (pass/fail/unknown), and notes. Unknown cannot be accepted. No independent certification or publishing."}

def review(project_id,report,scene_id=None):
    with _project(project_id) as (folder,path,s):
        source,sha,row=_review_path(folder,s,scene_id)
        evidence=row.get("evidence")
        if not isinstance(report,dict) or set(report)!={"project_id","scene_id","origin","video_sha256","proxy_sha256","checks","notes"}:
            raise ValueError("Invalid review report")
        if report["project_id"]!=project_id or report["scene_id"]!=scene_id:raise ValueError("Review scope mismatch")
        if report["origin"] not in ("chatgpt_director","operator_reviewed"):raise ValueError("Unknown reviewer")
        if not evidence or any(report[k]!=evidence[k] for k in ("video_sha256","proxy_sha256")) or clips._sha(source)!=sha:
            raise ValueError("Review must match requested actual media evidence")
        expected=set(CHECKS)|({"continuity"} if scene_id is None else set())
        checks=report["checks"]
        if not isinstance(checks,dict) or set(checks)!=expected or any(v not in ("pass","fail","unknown") for v in checks.values()):
            raise ValueError("Review must cover all required dimensions")
        report={**report,"notes":_text(report["notes"],"review notes",1200)}
        accepted=all(v=="pass" for v in checks.values())
        if scene_id is None:
            s["film_review"]=report
            s["stage"]="ready_for_user_review" if accepted else "film_needs_revision"
        else:
            if accepted:clips.approve_clip(folder/"work",scene_id,row["version"])
            row.update(review=report,status="locked" if accepted else "needs_revision")
        _write(path,s)
        return _summary(s)

def revise(project_id,scene_id,binding):
    with _project(project_id) as (_,path,s):
        row=_scene(s,scene_id)
        if s["stage"]=="film_needs_revision":
            # Explicitly unlock only the clip named by the director after a film rejection.
            if row["status"]!="locked":raise ValueError("No locked clip to revise")
        elif s["stage"]!="clip_production" or row["status"]!="needs_revision":
            raise ValueError("Only a rejected clip may be revised")
        if row["attempts"]>=clips.MAX_VERSIONS:raise ValueError("Clip attempt budget exhausted")
        if not isinstance(binding,dict) or binding.get("scene_id")!=scene_id:raise ValueError("Binding must target rejected scene")
        bindings=[binding if b["scene_id"]==scene_id else b for b in s["bindings"]]
        plan=scene_direction.compile(s["direction"],bindings)
        resolution=s["resolution"]
        new_input=clips._input(plan,scene_id,resolution)[1]
        if new_input==clips._input(s["plan"],scene_id,resolution)[1] or new_input in row.get("rendered_inputs",[]):
            raise ValueError("Revision must change rejected clip input")
        for other in s["scenes"]:
            if other!=scene_id and clips._input(plan,other,resolution)[1]!=clips._input(s["plan"],other,resolution)[1]:
                raise ValueError("Revision changes another clip")
        s.update(plan=plan,bindings=bindings,stage="clip_production")
        s.pop("export",None);s.pop("film_review",None);s.pop("diagnostic",None)
        s["scenes"][scene_id]={"status":"ready_to_render","attempts":row["attempts"],"previous_review":row.get("review"),"rendered_inputs":row.get("rendered_inputs",[])}
        _write(path,s)
        return _summary(s)

def assemble(project_id):
    with _project(project_id) as (folder,path,s):
        if s["stage"]!="clip_production" or any(r["status"]!="locked" for r in s["scenes"].values()):
            raise ValueError("All clips must be locked by director review before assembly")
        root=folder/"work";versions={sid:r["version"] for sid,r in s["scenes"].items()}
        storage_check(_root())
        for sid,version in versions.items():
            clip_folder,record=clips._checked(root,sid,version)
            if not clips._approved(clip_folder,record) or record["video_sha256"]!=s["scenes"][sid]["video_sha256"]:
                raise ValueError("Locked clip changed")
        result=clips.assemble_preview(s["plan"],root,versions,s["resolution"])
        s["export"]={k:result[k] for k in ("export_id","video_sha256","quality","assembly","caption_audit","audio_audit","duplicate_review","motion_review")}
        s["export"]["relative_video"]="work/previews/"+result["export_id"]+"/preview.mp4"
        audio=result["audio_audit"]; captions=result["caption_audit"]
        failures=[]
        if audio.get("passes") is not True:failures.append("audio_audit_not_passed")
        if captions.get("status")!="measured" or captions.get("overlap_count") or captions.get("out_of_bounds_count"):
            failures.append("caption_timing_invalid_or_unknown")
        s["export"]["technical_blockers"]=failures
        s["stage"]="film_needs_revision" if failures else "awaiting_film_review"
        _write(path,s)
        return _summary(s)

def assemble_diagnostic(project_id):
    """Export a private diagnostic while creative reviews are held; never lock clips."""
    with _project(project_id) as (folder,path,s):
        if s["stage"]!="clip_production" or any(
                r["status"] not in ("awaiting_review","needs_revision","locked") or
                r.get("technical_status")!="review_required" for r in s["scenes"].values()):
            raise ValueError("Diagnostic requires technically admissible rendered clips")
        root=folder/"work"
        versions={sid:r["version"] for sid,r in s["scenes"].items()}
        for sid,version in versions.items():
            _,record=clips._checked(root,sid,version)
            if record["video_sha256"]!=s["scenes"][sid]["video_sha256"]:
                raise ValueError("Diagnostic clip changed")
        previous=s.get("diagnostic")
        if previous and previous["versions"]==versions:
            export=clips._safe_child(root/"previews",previous["export_id"],clips._VERSION)/"preview.mp4"
            if clips._sha(export)!=previous["video_sha256"]:raise ValueError("Diagnostic export changed")
            return previous
        storage_check(_root())
        result=clips.assemble_preview(s["plan"],root,versions,s["resolution"])
        diagnostic={k:result[k] for k in ("export_id","video_sha256","quality","assembly","caption_audit","audio_audit","duplicate_review","motion_review")}
        diagnostic.update(versions=versions,review_status="diagnostic_not_approved",published=False,
                          editorially_verified=False,relative_video="work/previews/"+result["export_id"]+"/preview.mp4")
        s["diagnostic"]=diagnostic;_write(path,s)
        return diagnostic
