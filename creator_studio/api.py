"""Local dashboard API. Run one worker on loopback only."""
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field
from typing import Literal
from .dashboard import DASHBOARD
from .planner import plan_story
from .jobs import submit, status, folder_for


app=FastAPI(title="Creator Studio AI", version="0.3.0")

@app.get("/health")
def health():
    import shutil
    binaries={name: bool(shutil.which(name)) for name in ("ffmpeg","ffprobe")}
    binaries["espeak"]=bool(shutil.which("espeak-ng") or shutil.which("espeak"))
    return {"ready":all(binaries.values()),"binaries":binaries,"publishing":False}

class Graphic(BaseModel):
    layout: Literal["sequence", "comparison"]
    placement: Literal["standalone", "overlay"] = "standalone"
    labels: list[str] = Field(min_length=2,max_length=3)
    motion: Literal["stage_progression", "rotation", "separation", "hinge_open", "hinge_close"] | None = None
    render_style: Literal["studio_3d"] | None = None
    studio_model: Literal["gear_pair", "spoked_wheel", "turbine_rotor", "transport_channel",
                          "layer_stack", "network_relay", "seed_germination", "component_assembly",
                          "door_open", "door_close", "lid_open", "lid_close", "lid_tray", "gate_cart"] | None = None
    studio_camera: Literal["fixed", "arc", "story_reveal"] | None = None
    studio_look: Literal["classic", "cinematic"] | None = None
    studio_annotation: Literal["beat", "captions_only"] | None = None

class Scene(BaseModel):
    narration: str = Field(min_length=1,max_length=350)
    heading: str = Field(default="",max_length=100)
    query: str = Field(default="",max_length=120)
    graphic: Graphic | None = None
    source_url: str | None = Field(default=None,max_length=2048)
    visual: Literal["auto","orbit","network","chip","horizon"] = "auto"

class Project(BaseModel):
    title: str = Field(min_length=1,max_length=160)
    format: str = "vertical"
    voice: str = "bm_george"
    tts: str = "espeak"
    stock: bool = False
    scenes: list[Scene] = Field(min_length=1,max_length=30)

class StoryRequest(BaseModel):
    topic: str = Field(min_length=1,max_length=80)
    facts: list[str] = Field(default_factory=list,max_length=2)
    source_urls: list[str] = Field(default_factory=list,max_length=2)

@app.post("/storyboard")
def storyboard(request: StoryRequest):
    try:
        return plan_story(request.topic, request.facts, request.source_urls)
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from exc

@app.get("/",response_class=HTMLResponse)
def home():
    return DASHBOARD


@app.post("/jobs",status_code=202)
def create_job(project:Project):
    try:
        return submit(project.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(429,str(exc)) from exc

@app.post("/jobs/scene-plan",status_code=202)
def create_scene_plan_job(plan: dict):
    try:
        if plan.get("schema_version") != 1:
            raise ValueError("Provide scene plan schema_version 1")
        return submit(plan)
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(429,str(exc)) from exc

@app.get("/jobs/{job_id}")
def get_job(job_id:str):
    try:
        return status(job_id)
    except (ValueError,FileNotFoundError) as exc:
        raise HTTPException(404,"Job not found") from exc

@app.get("/jobs/{job_id}/{asset}")
def asset(job_id:str,asset:str):
    names={"video":("final.mp4","video/mp4"),"captions":("captions.srt","application/x-subrip")}
    if asset not in names:
        raise HTTPException(404)
    try:
        folder=folder_for(job_id)
        if status(job_id)["state"]!="completed":
            raise HTTPException(409,"Job not complete")
    except (ValueError,FileNotFoundError) as exc:
        raise HTTPException(404) from exc
    name,mime=names[asset]
    if not (folder/name).is_file():
        raise HTTPException(404,"Output missing")
    return FileResponse(folder/name,media_type=mime)
