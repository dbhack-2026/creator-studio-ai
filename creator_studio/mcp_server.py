"""MCP tools for local clients. The default stdio transport is private."""
import argparse
import os
from typing import Any
from urllib.parse import urlsplit
from mcp.server.transport_security import TransportSecuritySettings
from mcp.server.fastmcp import FastMCP
from .engine import search_stock
from .jobs import submit,status
from .planner import plan_story, plan_script

origin=os.getenv("CREATOR_ORIGIN","")
security=None
if origin:
    host=urlsplit(origin).netloc
    security=TransportSecuritySettings(enable_dns_rebinding_protection=True,
        allowed_hosts=[host],allowed_origins=[origin])
mcp=FastMCP("Creator Studio AI",host="127.0.0.1",port=8765,
           stateless_http=True,json_response=True,transport_security=security)

@mcp.tool()
def draft_storyboard(topic: str, facts: list[str] | None = None, source_urls: list[str] | None = None) -> dict:
    """Create an editable short-video draft and metadata. Supply reviewed facts and optional matching source URLs; does not verify, research, render, or publish."""
    return plan_story(topic, facts, source_urls)

@mcp.tool()
def create_video(title: str, scenes: list[dict[str,Any]], format: str="vertical",
                 voice: str="bm_george", tts: str="espeak", stock: bool=False) -> dict:
    """Render original narration and visuals into an MP4; each scene has narration, optional heading, stock query, and graphic object (layout: sequence/comparison, labels: two or three distinct spoken phrases in narration order; placement: overlay for short annotations over selected media, or standalone for an explainer plate). Never publishes."""
    return submit(dict(title=title,scenes=scenes,format=format,voice=voice,tts=tts,stock=stock))

@mcp.tool()
def create_video_from_plan(plan: dict[str, Any]) -> dict:
    """Submit a version 1 declarative scene plan; stable scene IDs, subject/action/setting,
    narration, and per-scene stock, adaptive, original_graphic, provided_image or cinematic_scene media strategy.
    Local cinematic_scene accepts explicit {model: pipe_flow, flow_speed: 0.5–2, cut_fraction: 0.3–0.7}; requires Blender and never substitutes a still.
    For provided_image, stage an original keyframe and supply the returned visual_asset; no stock fallback.
    Standalone sequence graphics optionally accept motion: stage_progression, rotation,
    separation, hinge_open or hinge_close for abstract schematic animation; never a literal subject reconstruction.
    Optional render_style: studio_3d requests local CPU-native abstract geometry;
    Compatible studio_model options: gear_pair, spoked_wheel, turbine_rotor (rotation);
    transport_channel, network_relay, seed_germination, component_assembly, lid_tray, gate_cart
    (stage_progression); layer_stack (separation); door_open/lid_open (hinge_open),
    door_close/lid_close (hinge_close). Studio_camera: fixed, arc,
    or story_reveal (stage progression only).
    studio_look: classic (default) or cinematic (shared palette and framing).
    studio_annotation: beat (default) or captions_only (no duplicate beat text).
    Falls back to 2D when disabled or outside budget. No publishing."""
    if plan.get("schema_version") != 1:
        raise ValueError("Provide scene plan schema_version 1")
    return submit(plan)

@mcp.tool()
def create_editorial_video(title: str, script: str, format: str="vertical",
                           voice: str="bm_george", tts: str="kokoro", stock: bool=False) -> dict:
    """Local-only Full HD editorial preview from any supplied script.
    Uses the same independently revised clip pipeline as scene-plan jobs.
    Draft planning is deterministic; factual research and human review remain separate.
    Stock discovery is opt-in. Never publishes."""
    plan = plan_script(title, script, stock=stock, tts=tts, voice=voice,
                       format=format, production_profile="editorial_v1")
    return submit(plan)

@mcp.tool()
def prepare_visual_briefs(plan: dict[str, Any]) -> list[dict]:
    """Return exact-scene creative briefs for ChatGPT or another human-directed image workflow.
    No external API calls, publishing or automatic fact verification."""
    from .visual_asset import briefs
    return briefs(plan)

@mcp.tool()
def prepare_directed_sequence(direction: dict[str, Any]) -> dict:
    """Compile narration-bound image and motion briefs with one shared continuity style.
    ChatGPT or an operator supplies the creative direction; no remote calls."""
    from .scene_direction import requests
    return requests(direction)

@mcp.tool()
def prepare_semantic_scene(asset: dict[str, Any], scene_id: str, intent: str) -> dict:
    """Return a source-bound image preview and semantic region assignment brief. A vision director must inspect it."""
    from .semantic_regions import prepare
    return prepare(asset,scene_id,intent)

@mcp.tool()
def bind_semantic_scene(asset: dict[str, Any], scene_id: str, analysis: dict[str, Any]) -> dict:
    """Convert director-attested material and occluder observations to a local layered scene; no model inference."""
    from .semantic_regions import bind
    return bind(asset,scene_id,analysis)

@mcp.tool()
def create_directed_sequence(direction: dict[str, Any], bindings: list[dict[str, Any]]) -> dict:
    """Bind reviewed original images, layered animation direction and optional
    per-scene narration to the exact scene IDs, then submit a local preview."""
    from .scene_direction import compile
    return submit(compile(direction,bindings))

@mcp.tool()
def stage_original_image(image_base64: str, origin: str="chatgpt_generated",
                         camera: str="push") -> dict:
    """Local-only bounded image handoff. Supply base64 bytes of an original image
    you have reviewed and are authorized to use. Returns a content-addressed
    visual_asset for a scene with media_strategy provided_image.
    Camera movement by default; optional visual_asset.motion declares a directional region effect or layered_scene with original actor source, matched detail plate, independent paths and optional flow region. No claim of physical simulation."""
    from .visual_asset import stage_base64
    return stage_base64(image_base64, origin, camera)

@mcp.tool()
def stage_narration_audio(wav_base64: str, narration: str, origin: str="operator_supplied",
                          chunks: list[dict[str, Any]] | None=None) -> dict:
    """Stage reviewed mono PCM16 WAV speech, optional exact sample timing, no provider invocation."""
    from .narration_asset import stage_base64
    return stage_base64(wav_base64,narration,origin=origin,chunks=chunks)

@mcp.tool()
def start_production(topic: str, format: str="vertical", resolution: int=1080) -> dict:
    """Create a resumable private local production and request creative direction."""
    from .orchestrator import start
    return start(topic,format,resolution)

@mcp.tool()
def submit_production_direction(project_id: str, direction: dict[str, Any]) -> dict:
    """Submit ChatGPT's structured storyboard and obtain asset briefs."""
    from .orchestrator import direct
    return direct(project_id,direction)

@mcp.tool()
def bind_production_assets(project_id: str, bindings: list[dict[str, Any]]) -> dict:
    """Bind reviewed originals to the project; no remote generation."""
    from .orchestrator import bind
    return bind(project_id,bindings)

@mcp.tool()
def render_production_clip(project_id: str, scene_id: str) -> dict:
    """Render or recover one immutable clip, never rerender locked clips."""
    from .orchestrator import render_next
    return render_next(project_id,scene_id)

@mcp.tool()
def request_production_review(project_id: str, scene_id: str | None=None) -> dict:
    """Return bounded full-duration audiovisual review proxy and bound evidence digests."""
    from .orchestrator import review_request
    return review_request(project_id,scene_id)

@mcp.tool()
def submit_production_review(project_id: str, report: dict[str, Any], scene_id: str | None=None) -> dict:
    """Record external director review; only all-pass checks can lock a clip."""
    from .orchestrator import review
    return review(project_id,report,scene_id)

@mcp.tool()
def revise_production_clip(project_id: str, scene_id: str, binding: dict[str, Any]) -> dict:
    """Replace the rejected scene's asset binding without touching other clips."""
    from .orchestrator import revise
    return revise(project_id,scene_id,binding)

@mcp.tool()
def assemble_production(project_id: str) -> dict:
    """Assemble locked clips into a private film awaiting full-film review."""
    from .orchestrator import assemble
    return assemble(project_id)

@mcp.tool()
def assemble_production_diagnostic(project_id: str) -> dict:
    """Private technically admissible diagnostic only; does not approve clips or film."""
    from .orchestrator import assemble_diagnostic
    return assemble_diagnostic(project_id)

@mcp.tool()
def get_production_status(project_id: str) -> dict:
    """Read persisted production state and next required stage."""
    from .orchestrator import status
    return status(project_id)

@mcp.tool()
def get_job_status(job_id:str)->dict:
    """Return persisted render status, credits for source footage, and local preview path if complete."""
    return status(job_id)

@mcp.tool()
def find_stock_footage(query:str,orientation:str="portrait",limit:int=5)->list[dict]:
    """Search Pexels using an optional free API key; returns source attribution."""
    return search_stock(query,orientation,limit)

@mcp.tool()
def review_video(job_id:str)->dict:
    """Get local output paths for a completed job. No external uploads."""
    result=status(job_id)
    if result["state"]=="completed":
        result["files"]={"video":f"{job_id}/final.mp4","captions":f"{job_id}/captions.srt"}
        if origin:
            result["review_url"]=origin+f"/jobs/{job_id}/video"
            result["review_auth"]="Open in browser with owner credentials; not a public link"
    return result

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--transport",choices=["stdio","streamable-http"],default="stdio")
    args=parser.parse_args()
    if os.getenv("CREATOR_CLOUD")=="1":
        parser.error("Use creator_studio.cloud:app for protected cloud hosting")
    mcp.run(transport=args.transport)

if __name__=="__main__":
    main()
