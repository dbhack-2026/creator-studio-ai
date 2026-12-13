"""Local dashboard API. Run one worker on loopback only."""
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field
from .jobs import submit, status, folder_for


app=FastAPI(title="Creator Studio AI", version="0.3.0")

@app.get("/health")
def health():
    import shutil
    binaries={name: bool(shutil.which(name)) for name in ("ffmpeg","ffprobe")}
    binaries["espeak"]=bool(shutil.which("espeak-ng") or shutil.which("espeak"))
    return {"ready":all(binaries.values()),"binaries":binaries,"publishing":False}

class Scene(BaseModel):
    narration: str = Field(min_length=1,max_length=350)
    heading: str = Field(default="",max_length=100)
    query: str = Field(default="",max_length=120)

class Project(BaseModel):
    title: str = Field(min_length=1,max_length=160)
    format: str = "vertical"
    voice: str = "bm_george"
    tts: str = "espeak"
    stock: bool = False
    scenes: list[Scene] = Field(min_length=1,max_length=30)

@app.get("/",response_class=HTMLResponse)
def home():
    return """<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><title>Creator Studio AI</title>
<style>body{font:16px system-ui;background:#101a30;color:#eee;max-width:760px;margin:40px auto;padding:20px}textarea{width:100%;height:300px;background:#202e43;color:white}button{padding:12px}video{width:100%;max-height:65vh}pre{white-space:pre-wrap}</style>
<h1>Creator Studio AI</h1><p>Local video production. Edit project JSON and render. No publishing.</p>
<textarea id="spec">{"title":"Hello tomorrow","scenes":[{"heading":"The future is here","narration":"Imagine a world where technology works for you."}]}</textarea>
<button id="create">Render video</button><pre id="state"></pre><video id="preview" controls hidden></video>
<script>let timer;const state=document.getElementById('state'),v=document.getElementById('preview');document.getElementById('create').onclick=async()=>{clearInterval(timer);v.hidden=true;try{const r=await fetch('/jobs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(JSON.parse(document.getElementById('spec').value))});const j=await r.json();state.textContent=JSON.stringify(j,null,2);if(!r.ok)return;timer=setInterval(async()=>{const s=await(await fetch('/jobs/'+j.id)).json();state.textContent=JSON.stringify(s,null,2);if(s.state==='completed'){clearInterval(timer);v.src=s.preview_path;v.hidden=false}else if(['failed','interrupted'].includes(s.state))clearInterval(timer)},1500)}catch(e){state.textContent=e.message}}</script>"""

@app.post("/jobs",status_code=202)
def create_job(project:Project):
    try:
        return submit(project.model_dump())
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
