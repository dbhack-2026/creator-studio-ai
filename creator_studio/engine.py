"""Single-user CPU renderer. No paid API calls."""
from __future__ import annotations

import json
import hashlib
import os
import re
import shutil
import subprocess
import textwrap
from pathlib import Path
from urllib.parse import urlparse, urlsplit

import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps
from .quality import frame_duration, scene_filter, caption_filter, inspect_export
from .limits import cloud_mode, stock_admit, storage_check, compact_mode
from .storycraft import caption_blocks, caption_text, scene_palette
from .caption_audit import audit_captions
from .caption_placement import plan_caption_placement
from .visual_plan import capabilities, selection_evidence
from .editorial import review_shots, assess_presentation
from .frame_motion import review_export_motion, sample_shot
from .continuity import original_playback, review_original_continuity
from .motion_selection import MotionSelectionBudget, select_verified_interval, select_verified_reframe
from .semantic import SemanticVerifier, assess_image, requires_pixel_gate, assess_editorial_image, assess_editorial_clip
from .visuals import VISUALS, draw_illustration
from .hybrid import validate_explainer, render_explainer, style_for, identity as explainer_identity, MAX_FRAMES as EXPLAINER_MAX_FRAMES, FPS as EXPLAINER_FPS, cut_frame
from .hybrid_footage import choose_footage
from .motion_design import validate_graphic, draw_graphic, reveal_filter, draw_overlays, overlay_graph
from .local_media import local_candidates
from .audio_mix import music_config, mix_filter, repair_encoded_peak
from . import commons, openverse, archive_media, pexels, web_handoff, commons_reference

ROOT = Path(os.getenv("CREATOR_DATA", "data")).resolve()
ROOT.mkdir(parents=True, exist_ok=True)
MAX_BYTES = 80 * 1024 * 1024
VOICES = {"af_heart", "am_michael", "bf_emma", "bm_george"}

def validate(spec: dict) -> dict:
    title = str(spec.get("title", "")).strip()
    if not title or len(title) > 160:
        raise ValueError("Title must be 1–160 characters")
    fmt = spec.get("format", "vertical")
    if fmt not in ("vertical", "landscape"):
        raise ValueError("Unsupported format")
    voice = spec.get("voice", "bm_george")
    if voice not in VOICES:
        raise ValueError("Unsupported voice")
    tts = spec.get("tts", "espeak")
    if tts not in ("espeak", "kokoro"):
        raise ValueError("Unsupported TTS engine")
    raw = spec.get("scenes")
    if not isinstance(raw, list) or not 1 <= len(raw) <= 30:
        raise ValueError("Provide 1–30 scenes")
    scenes = []
    for s in raw:
        if not isinstance(s, dict):
            raise ValueError("Each scene must be an object")
        narration = str(s.get("narration", "")).strip()
        heading = str(s.get("heading", "")).strip()
        query = str(s.get("query", "")).strip()
        if not narration or len(narration) > 350 or len(heading) > 100 or len(query) > 120:
            raise ValueError("Scene narration must be 1–350 characters; heading/query too long")
        if len(narration.split()) > 42:
            raise ValueError("Keep each scene under 43 words for readable captions")
        visual = s.get("visual", "auto")
        if visual not in ("auto", *VISUALS):
            raise ValueError("Unsupported illustration style")
        scene = {"narration": narration, "heading": heading, "query": query, "visual": visual}
        if s.get("graphic") is not None:
            scene["graphic"] = validate_graphic(s["graphic"], narration)
        if s.get("explainer") is not None:
            if s.get("graphic") is not None:
                raise ValueError("Explainer and graphic are mutually exclusive")
            scene["explainer"] = validate_explainer(s["explainer"])
        if "studio_motion" in s:
            if (s["studio_motion"] is not True or not query or
                    s.get("graphic") is not None or s.get("explainer") is not None):
                raise ValueError("Studio motion requires a subject query and no alternate visual direction")
            scene["studio_motion"] = True
        if "studio_alternative" in s:
            if (s["studio_alternative"] is not True or not query or
                    "explainer" not in scene or "studio_motion" in scene or s.get("source_url") is not None or
                    "coverage" in scene["explainer"]):
                raise ValueError("Studio alternative requires an authored explainer and local subject query")
            scene["studio_alternative"] = True
        if "footage_alternative" in s:
            if (s["footage_alternative"] is not True or not query or "explainer" not in scene
                    or "studio_alternative" in scene or "studio_motion" in scene):
                raise ValueError("Footage alternative requires one authored explainer and a subject query")
            scene["footage_alternative"] = True
        source = s.get("source_url")
        if source is not None:
            if not isinstance(source, str) or len(source) > 2048 or any(c.isspace() or ord(c) < 32 for c in source):
                raise ValueError("Invalid source URL")
            parsed = urlsplit(source)
            if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username is not None or parsed.password is not None:
                raise ValueError("Source URLs must be HTTP(S) without credentials")
            scene["source_url"] = source
        scenes.append(scene)
    return {"title": title, "format": fmt, "voice": voice, "tts": tts,
            "scenes": scenes, "stock": bool(spec.get("stock", False))}

def run(args: list[str], cwd: Path | None = None, timeout: int = 180) -> str:
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError(f"{args[0]} failed: {result.stderr[-1600:]}")
    return result.stdout

def duration(path: Path) -> float:
    value = float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                       "-of", "default=noprint_wrappers=1:nokey=1", str(path)]).strip())
    if not 0 < value < 600:
        raise ValueError("Unexpected media duration")
    return value

def atomic_json(path: Path, data: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)

def timestamp(seconds: float) -> str:
    ms = max(0, round(seconds * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"

def captions_for(text: str, start: float, length: float, index: int) -> tuple[list[str], int]:
    # Sentence/phrase timing is proportional within a measured scene, not word alignment.
    words = text.split()
    if not words:
        return [], index
    blocks = caption_blocks(text, duration=length)
    elapsed = 0
    entries = []
    for block in blocks:
        cursor = start + length * elapsed / len(words)
        elapsed += len(block)
        end = start + length * elapsed / len(words)
        safe = caption_text(block)
        entries.append(f"{index}\n{timestamp(cursor)} --> {timestamp(end)}\n{safe}\n")
        index += 1
    return entries, index


def search_stock(query: str, orientation: str = "portrait", limit: int = 5) -> list[dict]:
    key = os.getenv("PEXELS_API_KEY")
    if orientation not in ("portrait", "landscape"):
        raise ValueError("Invalid orientation")
    if not query.strip() or len(query)>120:
        raise ValueError("Stock query must be 1–120 characters")
    if not key:
        return []
    stock_admit(ROOT)
    response = requests.get("https://api.pexels.com/videos/search",
                            params={"query": query, "orientation": orientation, "per_page": max(1,min(limit,10))},
                            headers={"Authorization": key}, timeout=20, allow_redirects=False)
    response.raise_for_status()
    found = []
    for video in response.json().get("videos", []):
        variants = [f for f in video.get("video_files", [])
                    if f.get("file_type") == "video/mp4"
                    and f.get("width") and f.get("height")
                    and urlparse(f.get("link", "")).scheme == "https"
                    and urlparse(f.get("link", "")).hostname == "videos.pexels.com"]
        if not variants:
            continue
        pick = min(variants, key=lambda f: abs(min(f["width"], f["height"]) - 1080))
        source = video.get("url") or ""
        author = video.get("user", {}).get("name")
        if not source.startswith("https://www.pexels.com/video/") or not author:
            continue
        found.append({"url": pick["link"], "source": source,
                      "photographer": author, "provider": "pexels",
                      "kind": "video", "license": "Pexels License",
                      "license_url": "https://www.pexels.com/license/",
                      "duration": video.get("duration")})
    return found

def timed_captions(text, chunks, start, length, index):
    """Use measured neural chunk boundaries; estimate phrases only within each chunk."""
    import math
    if not chunks or " ".join(" ".join(c[0].split()) for c in chunks) != " ".join(text.split()) or any(not math.isfinite(c[1]) or c[1] <= 0 for c in chunks):
        entries, index = captions_for(text, start, length, index)
        return entries, index, False
    total = sum(c[1] for c in chunks)
    if total > length + 0.1:
        entries, index = captions_for(text, start, length, index)
        return entries, index, False
    cursor = start
    entries = []
    for phrase, seconds in chunks:
        duration = min(seconds, max(0.0, start + length - cursor))
        if duration <= 0:
            entries, index = captions_for(text, start, length, index - len(entries))
            return entries, index, False
        part, index = captions_for(phrase, cursor, duration, index)
        entries.extend(part)
        cursor += duration
    return entries, index, True


def select_stock(matches: list[dict], used: set[str], seconds: float, previous_composition=None) -> list[dict]:
    """Prefer unused footage long enough for narration; never repeat a clip."""
    unique = {}
    for item in matches:
        identity = item.get("source") or item["url"]
        if identity not in used:
            unique.setdefault(identity, item)
    return sorted(unique.values(), key=lambda item: (
        (item.get("duration") or 0) < seconds,
        bool(previous_composition and item.get("composition_id") == previous_composition),
        -min(item.get("duration") or 0, seconds)))


def iter_stock_candidates(providers, used: set[str], seconds: float, previous_composition=None, stop_after_provider=None):
    """Try providers lazily; exhausted or unavailable sources must not block fallback."""
    attempted = set(used)
    for provider in providers:
        try:
            matches = select_stock(provider(), attempted, seconds, previous_composition)
        except Exception as exc:
            __import__('logging').getLogger(__name__).warning('Visual provider failed: %s', type(exc).__name__)
            continue
        for item in matches:
            identity = item.get("source") or item["url"]
            if identity in attempted:
                continue
            attempted.add(identity)
            yield item
        if stop_after_provider and stop_after_provider():
            return


def download_stock(url: str, dest: Path) -> None:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != "videos.pexels.com" or parsed.username or parsed.password or parsed.port not in (None,443):
        raise ValueError("Only HTTPS Pexels video CDN URLs are permitted")
    try:
        with requests.get(url, stream=True, timeout=(10, 30), allow_redirects=False) as response:
            if response.status_code != 200:
                raise RuntimeError("Stock download failed")
            count = 0
            with dest.open("wb") as out:
                for chunk in response.iter_content(65536):
                    count += len(chunk)
                    if count > MAX_BYTES:
                        raise ValueError("Stock clip exceeds download limit")
                    out.write(chunk)
    except Exception:
        dest.unlink(missing_ok=True)
        raise

def font(size: int):
    for path in (os.getenv("CREATOR_FONT", ""), "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if path:
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                pass
    return ImageFont.load_default(size=size)

def card(path: Path, heading: str, title: str, size: tuple[int, int], number: int, visual: str = "auto") -> None:
    w, h = size
    im = Image.new("RGB", size, "#101a30")
    draw = ImageDraw.Draw(im)
    # A project retains one visual identity rather than rotating colors every scene.
    base, gradient, accent, outline = scene_palette(1 + sum(title.encode("utf-8")) % 4)
    for y in range(h):
        draw.line((0,y,w,y), fill=tuple(a+y*b//h for a,b in zip(base, gradient)))
    style = VISUALS[(number-1)%len(VISUALS)] if visual == "auto" else visual
    draw_illustration(im, style, accent, outline, number)
    lines = textwrap.wrap(heading or title, width=19 if h>w else 34)
    size_px = min(w//10, h//9)
    spacing = max(3, w//100)
    while size_px > 8:
        f = font(size_px)
        bounds = draw.multiline_textbbox((0,0),"\n".join(lines),font=f,spacing=spacing,align="center")
        if bounds[2]-bounds[0] <= w*.80 and bounds[3]-bounds[1] <= h*.20:
            break
        size_px -= 1
    draw.multiline_text((w*.5,h*.60), "\n".join(lines), anchor="mm", align="center", font=font(size_px), fill="white", spacing=spacing)
    draw.rectangle((w*.43,h*.735,w*.57,h*.739),fill=accent)
    im.save(path)

def speak(text: str, path: Path, engine: str, voice: str, pipeline=None) -> list[tuple[str, float]]:
    if engine == "kokoro":
        import numpy as np
        import soundfile as sf
        if pipeline is None:
            from kokoro import KPipeline
            pipeline = KPipeline(lang_code=voice[0], device="cpu")
        chunks = []
        timings = []
        for graphemes, _, audio in pipeline(text, voice=voice):
            if audio is None:
                continue
            samples = np.asarray(audio.numpy() if hasattr(audio, "numpy") else audio)
            if samples.ndim != 1 or not np.isfinite(samples).all():
                raise RuntimeError("Kokoro returned invalid audio")
            if samples.size:
                chunks.append(samples)
                timings.append((str(graphemes), samples.size / 24000))
        if not chunks:
            raise RuntimeError("Kokoro returned no audio")
        samples = np.concatenate(chunks)
        if not np.any(np.abs(samples) > 1e-5):
            raise RuntimeError("Kokoro returned silent audio")
        sf.write(path, samples, 24000)
        return timings
    else:
        binary = shutil.which("espeak-ng") or shutil.which("espeak")
        if not binary:
            raise RuntimeError("Install espeak-ng or choose Kokoro")
        run([binary, "-v", "en-gb" if voice.startswith("b") else "en-us",
             "-s", "155", "-w", str(path), "--", text])
        return []

def verification_crop(image, width, height, crop_anchor=.5):
    """Score the visible output-aspect content, not discarded landscape edges."""
    # Bound the verifier input while preserving the exact target aspect.
    scale = 640 / max(width, height)
    return ImageOps.fit(image.convert("RGB"),
                        (max(1, round(width * scale)), max(1, round(height * scale))),
                        centering=(crop_anchor,.5))


def preferred_studio_motion(root, query, length, size, budget):
    """Preflight a bounded, subject-matched original clip before static media.

    This is a motion proxy, not human relevance or editorial approval. Weak or
    unavailable motion is left for the existing normal provider fallback.
    """
    accepted = []
    candidates = [item for item in local_candidates(Path(root), query)
                  if item.get("kind") == "video" and item.get("license") == "original"
                  and item.get("visual_type") == "studio_3d"]
    for item in candidates[:2]:
        if not budget.available():
            break
        try:
            path = Path(item["url"])
            if path.stat().st_size > MAX_BYTES:
                continue
            evidence = budget.assess(path, duration(path), length, size)
            if evidence.get("status") == "sampled" and (evidence.get("candidate_fraction") or 0) >= .35:
                accepted.append({**item, "_preflight_motion": evidence})
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            continue
    return accepted


def select_studio_motion(root, query, used, output, size):
    """Select a bounded local original animation; no network or silent fallback."""
    if not root:
        raise ValueError("Studio motion requires an operator-prepared asset directory")
    candidates = [item for item in local_candidates(Path(root),query)
                  if item.get("kind")=="video" and item.get("license")=="original"
                  and item.get("visual_type")=="studio_3d" and not item.get("provider")
                  and isinstance(item.get("source"),str)
                  and re.fullmatch(r"original:[a-zA-Z0-9:_-]{1,140}",item["source"])
                  and item["source"] not in used]
    for match in candidates[:3]:
        source=Path(match["url"])
        try:
            if not 0<source.stat().st_size<=MAX_BYTES:
                continue
            shutil.copyfile(source,output)
            if not 0<output.stat().st_size<=MAX_BYTES:
                raise ValueError("Studio clip exceeds size limit")
            info=json.loads(run(["ffprobe","-v","error","-protocol_whitelist","file,pipe",
                "-format_whitelist","mov","-select_streams","v:0",
                "-show_entries","stream=width,height,codec_name:format=duration","-of","json",str(output)],timeout=10))
            streams=info["streams"]
            seconds=float(info["format"]["duration"])
            if (len(streams)!=1 or streams[0]["codec_name"]!="h264" or
                not 360<=min(streams[0]["width"],streams[0]["height"])<=max(streams[0]["width"],streams[0]["height"])<=1920 or
                not .8<seconds<=8):
                raise ValueError("Studio clip outside bounds")
            evidence=sample_shot(output,0.,seconds,output_size=size)
            if evidence.get("status")!="sampled" or evidence.get("candidate_seconds",0)<=0:
                raise ValueError("Studio clip lacks decoded subject-motion candidate evidence")
            with output.open("rb") as stream:
                digest=hashlib.file_digest(stream,"sha256").hexdigest()
            return match, evidence, digest
        except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError):
            output.unlink(missing_ok=True)
    raise ValueError("No unused, matching original studio clip passed motion checks")


def compare_hybrid_edits(studio, explainer, seconds, folder, index):
    """Compare both authored visual choices at the actual edit duration.

    Both previews use identical 360p crop and playback treatment. Never
    claim relevance or purposeful motion from the residual proxy.
    """
    w,h = 360,640
    playback,_ = original_playback(duration(studio),seconds)
    records = {}
    for name,path,filter_prefix in (("studio",studio,playback+","),("explainer",explainer,"")):
        preview=folder/f"hybrid-compare-{index:02}-{name}.mp4"
        try:
            run(["ffmpeg","-y","-v","error","-filter_threads","1","-i",str(path),
                 "-an","-vf",filter_prefix+scene_filter(w,h,animated=False,seconds=seconds),
                 "-t",f"{seconds:.6f}","-c:v","libx264","-threads","2","-preset","veryfast",
                 "-crf","23",str(preview)],timeout=30)
            evidence=sample_shot(preview,0.,seconds)
            records[name]={k:evidence.get(k) for k in ("status","candidate_seconds","sample_count")}
        finally:
            preview.unlink(missing_ok=True)
    scores=records
    # Require one complete sampled interval of improvement, not simply
    # motion somewhere in the source. Ties/unknown retain authored explainer.
    choose=(all(x["status"]=="sampled" for x in scores.values()) and
            scores["studio"]["candidate_seconds"] >= scores["explainer"]["candidate_seconds"]+.5)
    return {"method":"paired_decoded_360p_edit_proxy_v1","chosen":"studio" if choose else "explainer",
            "seconds":seconds,"evidence":records,"purposeful_motion_verified":False,
            "requires_human_review":True}


def render(spec: dict, folder: Path, resolution: int = 1080) -> dict:
    spec = validate(spec)
    if resolution not in (360,720,1080):
        raise ValueError("Unsupported resolution")
    if compact_mode() and (resolution != 360 or spec["stock"] or spec["tts"] != "espeak"):
        raise ValueError("Compact renders require 360p, offline eSpeak and no stock")
    if compact_mode() and (len(spec["scenes"]) > 4 or sum(len(s["narration"].split()) for s in spec["scenes"]) > 70):
        raise ValueError("Compact limit: 4 scenes and 70 words")
    explainer_count = sum("explainer" in s for s in spec["scenes"])
    if explainer_count and (cloud_mode() or compact_mode() or os.getenv("CREATOR_HYBRID_EXPLAINER")!="1" or explainer_count>8 or spec["format"]!="vertical"):
        raise ValueError("Explainers require explicit bounded local vertical mode")
    studio_count=sum(bool(s.get("studio_motion") or s.get("studio_alternative")) for s in spec["scenes"])
    if studio_count and (cloud_mode() or compact_mode() or os.getenv("CREATOR_HYBRID_EXPLAINER")!="1"
                         or spec["format"]!="vertical" or studio_count>3 or len(spec["scenes"])>8):
        raise ValueError("Studio motion requires bounded local hybrid mode")
    footage_count=sum(bool(s.get("footage_alternative")) for s in spec["scenes"])
    if footage_count and (not spec["stock"] or footage_count>2 or len(spec["scenes"])>8):
        raise ValueError("Footage alternatives require explicit stock permission and bounded hybrid mode")
    explainer_frames=0
    folder = folder.resolve()
    folder.mkdir(parents=True, exist_ok=True)
    w,h = (resolution, resolution*16//9) if spec["format"]=="vertical" else (resolution*16//9,resolution)
    w,h = w//2*2,h//2*2
    entries, credits, warnings, segments, visual_sources = [], [], [], [], []
    cursor, index = 0.0, 1
    used_stock = set()
    motion_budget = MotionSelectionBudget(not cloud_mode() and os.getenv("CREATOR_MOTION_SELECTION")=="1")
    interval_selection = motion_budget.enabled and os.getenv("CREATOR_INTERVAL_SELECTION") == "1"
    reframe_selection = interval_selection and os.getenv("CREATOR_REFRAME_SELECTION") == "1"
    prefer_studio_motion = motion_budget.enabled and os.getenv("CREATOR_PREFER_STUDIO_MOTION") == "1"
    continuous_original_motion = not cloud_mode() and os.getenv("CREATOR_CONTINUOUS_ORIGINAL_MOTION") == "1"
    measured_caption_scenes = 0
    pipeline = None
    verifier = None
    model_dir = os.getenv('CREATOR_SEMANTIC_MODEL')
    if model_dir and not cloud_mode():
        verifier = SemanticVerifier(model_dir)
    handoff_entries = []
    exact_references = None
    verified_search = (commons_reference.VerifiedVideoSearch() if verifier is not None and not cloud_mode()
                       and os.getenv("CREATOR_COMMONS_VERIFIED_SEARCH")=="1" else None)
    handoff_manifest = os.getenv('CREATOR_WEB_HANDOFF')
    if handoff_manifest and not cloud_mode() and not compact_mode() and verifier is not None:
        handoff_entries = web_handoff.load_handoff(handoff_manifest)
        if os.getenv("CREATOR_COMMONS_REFERENCES")=="1" and os.getenv("CREATOR_COMMONS")=="1":
            exact_references=commons_reference.ReferenceDiscovery(web_handoff.read_manifest(handoff_manifest))
    if spec['tts'] == 'kokoro':
        from kokoro import KPipeline
        pipeline = KPipeline(lang_code=spec['voice'][0], device='cpu')
    for i, scene in enumerate(spec["scenes"], 1):
        if cloud_mode():
            storage_check(ROOT)
        audio = folder/f"voice-{i:02}.wav"
        if pipeline is None:
            timings = speak(scene["narration"], audio, spec["tts"], spec["voice"])
        else:
            timings = speak(scene["narration"], audio, spec["tts"], spec["voice"], pipeline=pipeline)
        length = duration(audio)
        # Round upward so the last speech sample is not cut.
        length = frame_duration(length)
        if cloud_mode() and cursor+length > (45 if compact_mode() else 120):
            raise ValueError("Video exceeds configured cloud duration limit")
        visual = folder/f"stock-{i:02}.mp4"
        use_stock = False
        use_photo = False
        selected_original = False
        selected_studio = False
        asset_subject = None
        semantic_evidence = None
        asset_identity = None
        selected_match = None
        motion_selection = None
        deferred = None
        source_start = 0.0
        interval_evidence = None
        alternatives = 0
        graphic = scene.get("graphic")
        overlay_requested = bool(graphic and graphic.get("placement") == "overlay")
        explainer=scene.get("explainer")
        studio_digest=None
        hybrid_decision=None
        footage_decision=None
        footage_selected=False
        # An explicit alternative is different from a mandatory studio shot.
        # Render the authored explainer first within the existing native frame
        # budget, and keep it unless the permitted local alternative improves.
        if scene.get("studio_alternative"):
            n=round(length*EXPLAINER_FPS)
            if explainer_frames+n>EXPLAINER_MAX_FRAMES:
                raise ValueError("Explainer render frame budget exceeded")
            fallback=folder/f"explainer-{i:02}.mp4"
            explainer_frames+=render_explainer(explainer,fallback,(w,h),length)
            try:
                candidate_match,candidate_motion,candidate_digest=select_studio_motion(
                    os.getenv("CREATOR_STUDIO_MEDIA"),scene["query"],used_stock,visual,(w,h))
                hybrid_decision=compare_hybrid_edits(visual,fallback,length,folder,i)
            except (ValueError,OSError,RuntimeError,subprocess.SubprocessError):
                hybrid_decision={"chosen":"explainer","method":"authored_fallback_no_usable_comparison",
                                 "purposeful_motion_verified":False,"requires_human_review":True}
            if hybrid_decision["chosen"]=="studio":
                match,motion_selection,studio_digest=candidate_match,candidate_motion,candidate_digest
                selected_match=match
                used_stock.add(match["source"])
                asset_identity=match["source"]
                asset_subject=match.get("subject")
                credits.append({k:match[k] for k in ("source","photographer","license","license_url") if k in match})
                use_stock=selected_original=selected_studio=True
                explainer=None
                fallback.unlink(missing_ok=True)
            else:
                visual.unlink(missing_ok=True)
                visual=fallback
                use_stock=True
                asset_identity=explainer_identity(explainer)
                asset_subject=explainer["subject"]+" "+explainer["target"]
                selected_match={"provider":"original_explainer","license":"original","source":asset_identity,
                                "photographer":"Creator Studio AI","composition_id":"explainer:"+style_for(explainer)}
        elif scene.get("studio_motion"):
            match, motion_selection, studio_digest=select_studio_motion(
                os.getenv("CREATOR_STUDIO_MEDIA"),scene["query"],used_stock,visual,(w,h))
            selected_match=match
            used_stock.add(match["source"])
            asset_identity=match["source"]
            asset_subject=match.get("subject")
            credits.append({k:match[k] for k in ("source","photographer","license","license_url") if k in match})
            use_stock=selected_original=selected_studio=True
        elif explainer:
            n=round(length*EXPLAINER_FPS)
            if explainer_frames+n>EXPLAINER_MAX_FRAMES:
                raise ValueError("Explainer render frame budget exceeded")
            visual=folder/f"explainer-{i:02}.mp4"
            explainer_frames+=render_explainer(explainer,visual,(w,h),length)
            use_stock=True  # motion input path only; dedicated media kind below
            asset_identity=explainer_identity(explainer)
            asset_subject=explainer["subject"]+" "+explainer["target"]
            selected_match={"provider":"original_explainer","license":"original","source":asset_identity,
                            "photographer":"Creator Studio AI","composition_id":"explainer:"+style_for(explainer)}
            if scene.get("footage_alternative"):
                candidate=folder/f"hybrid-footage-{i:02}.mp4"
                cut=cut_frame(explainer,length)
                match, evidence, footage_decision = choose_footage(
                    handoff_entries, scene, verifier, used_stock, visual, candidate, length, (w,h),
                    cut/EXPLAINER_FPS if cut is not None else None, reference_discovery=exact_references,
                    caption_lines=timed_captions(scene["narration"], timings, 0, length, 1)[0],
                    subject_safe=os.getenv("CREATOR_SUBJECT_SAFE_CAPTIONS") == "1")
                if match is not None:
                    visual.unlink(missing_ok=True)
                    visual=candidate
                    selected_match=match
                    semantic_evidence=evidence
                    asset_identity=match["source"]
                    asset_subject=match.get("title")
                    used_stock.add(asset_identity)
                    credits.append({k:match[k] for k in ("source","photographer","license","license_url")})
                    explainer=None
                    footage_selected=True
        elif (not graphic or overlay_requested) and spec["stock"] and scene["query"]:
            try:
                local_root = os.getenv("CREATOR_LOCAL_MEDIA")
                studio_root = os.getenv("CREATOR_STUDIO_MEDIA")
                enabled = {provider for provider in ("commons", "openverse", "archive")
                           if os.getenv("CREATOR_" + provider.upper()) == "1"}
                license_discovery = verifier is not None and not cloud_mode() and os.getenv("CREATOR_COMMONS_LICENSE_DISCOVERY") == "1"
                plan = capabilities(
                    subject=scene["query"], narration=scene["narration"],
                    orientation="portrait" if h > w else "landscape",
                    cloud=cloud_mode(), semantic=verifier is not None, enabled=enabled,
                    pexels_video=search_stock, pexels_photo=pexels.discover,
                    commons_video=(lambda q: verified_search.discover(q,scene["narration"])) if verified_search is not None else (commons.discover_licensed_video if license_discovery else commons.discover_video),
                    commons_photo=commons.discover_licensed if license_discovery else commons.discover,
                    license_first=license_discovery,
                    archive_video=archive_media.discover, openverse_photo=openverse.discover,
                    studio=(lambda q: local_candidates(Path(studio_root), q)) if studio_root else None,
                    studio_motion=(lambda q: preferred_studio_motion(studio_root, q, length, (w,h), motion_budget)) if studio_root and prefer_studio_motion else None,
                    local=(lambda q: local_candidates(Path(local_root), q)) if local_root else None)
                providers = [step.discover for step in plan]
                if exact_references is not None:
                    providers.insert(0, lambda: exact_references.discover(scene["query"],scene["narration"]))
                if handoff_entries:
                    providers.insert(0, lambda: web_handoff.candidates(handoff_entries, scene["query"], scene["narration"]))
                previous = visual_sources[-1].get("composition_id") if visual_sources else None
                for match in iter_stock_candidates(providers, used_stock, length, previous, stop_after_provider=lambda: deferred is not None):
                    if deferred is not None:
                        if match.get("kind")=="image" or alternatives>=2 or not motion_budget.reserve_alternative():
                            break
                        alternatives+=1
                    visual = folder/f"stock-{i:02}.mp4"
                    semantic_evidence = None
                    candidate_motion = match.get("_preflight_motion") if match.get("license") == "original" and match.get("visual_type") == "studio_3d" and not match.get("provider") else None
                    candidate_start = 0.0
                    wide_reference = False
                    candidate_intervals = None
                    stage = "acquisition"
                    try:
                        if match.get("kind") == "image" and not cloud_mode():
                            if match.get("provider") == "commons":
                                source = folder/f"download-{i:02}.img"
                                commons.download(match["url"], source)
                            elif match.get("provider") == "openverse":
                                source = folder/f"download-{i:02}.img"
                                openverse.download(match["url"], source)
                            elif match.get("provider") == "pexels":
                                source = folder/f"download-{i:02}.img"
                                pexels.download(match["url"], source)
                            elif not match.get("provider") and (local_root or studio_root):
                                source = Path(match["url"])
                            else:
                                raise ValueError("Unapproved image source")
                            if source.stat().st_size > MAX_BYTES:
                                raise ValueError("Local image exceeds size limit")
                            visual = folder/f"photo-{i:02}.png"
                            stage = "image_decode"
                            with Image.open(source) as photo:
                                if photo.width * photo.height > 25000000:
                                    raise ValueError("Image exceeds pixel limit")
                                if verifier is not None and requires_pixel_gate(match):
                                    stage = "image_semantics"
                                    evidence = assess_editorial_image(verification_crop(photo, w, h), scene["query"], scene["narration"], verifier)
                                    if not evidence["accepted"]:
                                        __import__("logging").getLogger(__name__).warning("Semantic image rejection: %s", evidence)
                                        raise ValueError("Image failed semantic verification")
                                    semantic_evidence = evidence
                                photo.convert("RGB").save(visual)
                        elif not match.get("provider") and match.get("license") and (local_root or studio_root) and not cloud_mode():
                            source = Path(match["url"])
                            if source.stat().st_size > MAX_BYTES:
                                raise ValueError("Local clip exceeds size limit")
                            shutil.copyfile(source, visual)
                        elif match.get("provider") == "web_handoff" and not cloud_mode() and verifier is not None:
                            web_handoff.copy_verified(match, visual)
                        elif match.get("provider") == "commons" and not cloud_mode():
                            if match.get("acquisition") == "commons_exact_reference":
                                commons_reference.download_verified(match,visual)
                            else:
                                commons.download(match["url"], visual, video=True)
                        elif match.get("provider") == "archive" and not cloud_mode():
                            archive_media.download(match["url"], visual)
                        else:
                            download_stock(match["url"], visual)
                        if match.get("kind") != "image":
                            stage = "clip_probe"
                            if match.get("provider") == "web_handoff" or match.get("acquisition") == "commons_exact_reference":
                                stage = "handoff_probe"
                                # Do not auto-probe arbitrary playlists or network protocols.
                                info = json.loads(run(["ffprobe","-v","error","-protocol_whitelist","file,pipe",
                                    "-format_whitelist","mov,matroska,webm,ogg" if match.get("acquisition") == "commons_exact_reference" else "mov,matroska,webm","-select_streams","v:0",
                                    "-show_entries","stream=width,height,codec_name:format=duration","-of","json",str(visual)],timeout=10))
                                dims=info["streams"]
                                clip_seconds=float(info["format"]["duration"])
                                if len(dims)!=1 or dims[0]["codec_name"] not in (("h264","hevc","vp8","vp9","av1","theora") if match.get("acquisition") == "commons_exact_reference" else ("h264","hevc","vp8","vp9","av1")) or not 480<=min(dims[0]["width"],dims[0]["height"])<=max(dims[0]["width"],dims[0]["height"])<=3840 or not length<=clip_seconds<600:
                                    raise ValueError("Web handoff requires a complete sufficiently sized edit")
                                wide_reference = h>w and dims[0]["width"]/dims[0]["height"] > (w/h)*1.5
                            else:
                                clip_seconds = duration(visual)
                            if verifier is not None and requires_pixel_gate(match):
                                stage = "clip_duration"
                                if clip_seconds < length * .75:
                                    raise ValueError("External footage too short for edit")
                                frame = folder/f"verify-{i:02}.png"
                                stage = "clip_semantics"
                                def verify_at(offset, crop_anchor=.5):
                                    frames = []
                                    try:
                                        for fraction in (.15, .5, .85):
                                            frame.unlink(missing_ok=True)
                                            at = offset + min(clip_seconds-offset, length)*fraction
                                            run(["ffmpeg","-y","-v","error","-ss",f"{at:.6f}","-i",str(visual),"-frames:v","1","-vf","scale=640:-2",str(frame)])
                                            with Image.open(frame) as photo:
                                                frames.append(verification_crop(photo, w, h, crop_anchor))
                                        return assess_editorial_clip(frames, scene["query"], scene["narration"], verifier)
                                    except (OSError, RuntimeError, subprocess.SubprocessError):
                                        return {"accepted": False, "reason": "sample_decode_failed"}
                                    finally:
                                        frame.unlink(missing_ok=True)
                                if interval_selection:
                                    if reframe_selection and wide_reference:
                                        chosen, candidate_intervals = select_verified_reframe(
                                            visual, clip_seconds, length, (w,h), motion_budget, verify_at)
                                    else:
                                        chosen, candidate_intervals = select_verified_interval(
                                            visual, clip_seconds, length, (w,h), motion_budget,
                                            verify_at, allow_alternates=True)
                                    __import__("logging").getLogger(__name__).warning(
                                        "Verified interval attempts for scene %d: %s", i, candidate_intervals)
                                    if chosen is None:
                                        raise ValueError("No semantically accepted interval")
                                    candidate_start, semantic_evidence, candidate_motion = chosen
                                else:
                                    evidence = verify_at(0.)
                                    if not evidence["accepted"]:
                                        __import__("logging").getLogger(__name__).warning(
                                            "Semantic clip rejection: %s", evidence)
                                        raise ValueError("Video sampled frames failed semantic verification")
                                    semantic_evidence = evidence
                    except Exception as exc:
                        # Log controlled stages, not untrusted URLs or exception text.
                        provider = match.get("provider")
                        provider = provider if provider in ("commons","archive","openverse","pexels","web_handoff") else "local"
                        __import__('logging').getLogger(__name__).warning(
                            'Visual candidate rejected: scene=%d provider=%s stage=%s error=%s',
                            i, provider, stage, type(exc).__name__)
                        visual.unlink(missing_ok=True)
                        continue
                    if match.get("kind") != "image" and motion_budget.enabled:
                        if candidate_motion is None:
                            candidate_motion = motion_budget.assess(visual, clip_seconds, length, (w,h))
                        score = candidate_motion.get("candidate_fraction")
                        if deferred is not None or (score is not None and score < .60 and motion_budget.available()):
                            # Preserve the already-approved fallback. Extra candidates do not
                            # acquire credits or consume identity until actually selected.
                            if deferred is None or (score is not None and score > deferred[3].get("candidate_fraction",0)):
                                backup=folder/f"motion-fallback-{i:02}.mp4"
                                visual.replace(backup)
                                deferred=(backup,match,semantic_evidence,candidate_motion,candidate_start,candidate_intervals)
                            else:
                                visual.unlink(missing_ok=True)
                            if deferred[3].get("candidate_fraction",0) >= .60 or alternatives>=2:
                                break
                            continue
                    selected_match=match
                    motion_selection=candidate_motion
                    source_start=candidate_start
                    interval_evidence=candidate_intervals
                    break
                if deferred is not None:
                    backup,selected_match,semantic_evidence,motion_selection,source_start,interval_evidence=deferred
                    visual=folder/f"stock-{i:02}.mp4"
                    backup.replace(visual)
                if selected_match is not None:
                    match=selected_match
                    used_stock.add(match.get("source") or match["url"])
                    asset_identity=match.get("source") or match["url"]
                    asset_subject=match.get("title") or match.get("subject")
                    credits.append({k:match[k] for k in ("source","photographer","license","license_url") if k in match})
                    use_photo=match.get("kind")=="image"
                    selected_original=match.get("license")=="original"
                    selected_studio=selected_original and match.get("visual_type")=="studio_3d"
                    use_stock=not use_photo
                if not (use_stock or use_photo):
                    warnings.append(f"Scene {i}: no unused usable stock footage; using title card")
            except Exception as exc:
                warnings.append(f"Scene {i}: stock unavailable ({type(exc).__name__}); using title card")
        reveal = ""
        annotations = []
        if overlay_requested and (use_stock or use_photo):
            annotations = draw_overlays(folder, graphic, scene["narration"], spec["title"], (w,h), font, length, i)
        elif overlay_requested:
            warnings.append(f"Scene {i}: annotation omitted; no relevant underlying media")
        if graphic and not overlay_requested:
            visual = folder/f"graphic-{i:02}.png"
            background, regions = draw_graphic(visual, graphic, scene["narration"], spec["title"], scene["heading"], (w,h), font)
            reveal = reveal_filter(background, regions, length)
        elif not (use_stock or use_photo):
            visual = folder/f"card-{i:02}.png"
            card(visual, scene["heading"], spec["title"], (w,h), i, scene["visual"])
        fallback_style = VISUALS[(i-1) % len(VISUALS)] if scene["visual"] == "auto" else scene["visual"]
        visual_sources.append({**selection_evidence(selected_match, fallback_style=fallback_style), "semantic_evidence": semantic_evidence, "query": scene["query"], "asset_subject": asset_subject if isinstance(asset_subject, str) else None, "asset_identity": asset_identity, "scene_index": i-1, "animated_3d": bool(use_stock and selected_studio), "kind": "original_3d" if (use_photo or use_stock) and selected_studio else "original_illustration" if use_photo and selected_original else "stock_footage" if use_stock else "licensed_photo" if use_photo else "editorial_illustration"})
        if explainer:
            visual_sources[-1].update(kind="original_animated_explainer",animated_2d=True,explainer_direction=explainer,
                                      explainer_style=style_for(explainer),semantic_evidence=None)
            cut=cut_frame(explainer,length)
            if cut is not None:
                visual_sources[-1]["authored_cut_seconds"]=cut/EXPLAINER_FPS
        if footage_decision is not None:
            visual_sources[-1]["footage_alternative_decision"]=footage_decision
        if hybrid_decision is not None:
            visual_sources[-1]["hybrid_alternative_decision"]=hybrid_decision
        if studio_digest:
            visual_sources[-1].update(studio_motion_requested=True,asset_sha256=studio_digest,
                                      asset_bytes=visual.stat().st_size,
                                      relevance_verification="authored_subject_match_only")
        if motion_selection is not None:
            visual_sources[-1]["motion_selection"]={**motion_selection,"alternatives_attempted":alternatives}
        crop_anchor = (semantic_evidence or {}).get("crop_anchor",.5) if use_stock else .5
        if crop_anchor != .5:
            visual_sources[-1]["source_crop_anchor"]=crop_anchor
        if interval_evidence is not None:
            visual_sources[-1].update(source_start_seconds=source_start,
                source_edit_seconds=length, source_interval_attempts=interval_evidence)
        if graphic and not overlay_requested:
            visual_sources[-1].update(kind="original_motion_graphic", asset_provider="original_motion_graphic",
                composition_id="graphic:" + graphic["layout"], composition_method="authored_layout",
                graphic_labels=graphic["labels"], graphic_source_url=scene.get("source_url"),
                graphic_timing="estimated_narration_word_offsets", graphic_claim_verification="unverified")
        if overlay_requested:
            visual_sources[-1].update(annotation_status="rendered" if annotations else "omitted_no_media_or_duration",
                annotation_labels=graphic["labels"], annotation_timing="estimated_narration_word_offsets",
                annotation_source_url=scene.get("source_url"))
        segment = folder/f"segment-{i:02}.mp4"
        # A selected shifted interval fits entirely inside its source. Never
        # silently loop to an unverified part of the clip after the seek.
        playback_filter = ""
        if explainer or footage_selected:
            inputs = ["-i",str(visual)]
        elif use_stock and selected_studio and (continuous_original_motion or scene.get("studio_motion") or scene.get("studio_alternative")):
            source_seconds = duration(visual)
            playback_filter, playback = original_playback(source_seconds, length)
            visual_sources[-1]["playback_plan"] = playback
            inputs = ["-i",str(visual)]
        elif use_stock and source_start > 0:
            inputs = ["-ss",f"{source_start:.6f}","-i",str(visual)]
        elif use_stock:
            inputs = ["-stream_loop","-1","-i",str(visual)]
        else:
            inputs = ["-loop","1","-framerate","30","-i",str(visual)]
        vf = (playback_filter + "," if playback_filter else "") + scene_filter(w, h, animated=not use_stock and (not graphic or overlay_requested), variant=(i-1)%4, seconds=length, crop_anchor=crop_anchor) + reveal
        annotation_inputs = [arg for path, *_ in annotations for arg in ("-i", str(path))]
        video_args = (["-filter_complex_threads","1","-filter_complex",overlay_graph(vf,annotations),"-map","[vout]"]
                      if annotations else ["-map","0:v:0","-vf",vf])
        run(["ffmpeg","-y","-v","error","-filter_threads","1",*inputs,"-i",str(audio),*annotation_inputs,
             *video_args,"-map","1:a:0","-af","apad","-t",f"{length:.6f}","-c:v","libx264","-preset","veryfast",
             "-threads","1" if compact_mode() else "2","-crf","23","-c:a","aac","-ar","48000","-ac","1",str(segment)], timeout=240)
        segments.append(segment.name)
        actual = duration(segment)
        visual_sources[-1]["duration_seconds"] = actual
        part, index, measured = timed_captions(scene["narration"], timings, cursor, actual, index)
        measured_caption_scenes += int(measured)
        entries.extend(part)
        cursor += actual
    (folder/"captions.srt").write_text("\n".join(entries),encoding="utf-8")
    (folder/"concat.txt").write_text("".join(f"file '{name}'\n" for name in segments),encoding="utf-8")
    run(["ffmpeg","-y","-v","error","-f","concat","-safe","1","-i","concat.txt","-c","copy","joined.mp4"],cwd=folder)
    music_root = os.getenv("CREATOR_LOCAL_MUSIC") if not cloud_mode() else None
    audio_input = []
    audio_filter = ["-af","loudnorm=I=-16:TP=-1.5:LRA=11"]
    if music_root:
        music, credit = music_config(music_root)
        audio_input = ["-stream_loop","-1","-i",str(music)]
        audio_filter = ["-filter_complex",mix_filter(duration(folder/"joined.mp4")),"-map","0:v:0","-map","[out]"]
        credits.append({**credit,"kind":"music"})
    # Keep the original plain SRT. The opt-in local portrait path uses
    # an internally generated ASS only when decoded bands justify a move.
    placement = None
    caption_vf = caption_filter(h>w)
    if not cloud_mode() and h>w and os.getenv("CREATOR_SUBJECT_SAFE_CAPTIONS")=="1":
        placement = plan_caption_placement(folder, segments,
                                           [s["duration_seconds"] for s in visual_sources])
        if placement["status"]=="positioned":
            caption_vf = "ass=captions_positioned.ass"
    # libass burns phrase captions into final export. SRT is also retained separately.
    run(["ffmpeg","-y","-v","error","-filter_threads","1","-i","joined.mp4",*audio_input,"-vf",
         caption_vf,
         "-c:v","libx264","-threads","1" if compact_mode() else "2","-preset","veryfast","-crf","22",
         *audio_filter,"-c:a","aac","-ar","48000","-ac","1",
         "-movflags","+faststart","final.mp4"],cwd=folder,timeout=600)
    mastering = None
    # This additional bounded remediation is local-only; cloud runtime and
    # limits remain unchanged. The technical preview still gates actual audio.
    if not cloud_mode():
        mastering = repair_encoded_peak(folder/"final.mp4", folder/"joined.mp4",
                                       music if music_root else None,
                                       duration(folder/"joined.mp4"), w, h)
    quality = inspect_export(folder/"final.mp4", w, h)
    result = {"duration":quality["duration"],"width":w,"height":h,"quality":quality,
              "video":"final.mp4","captions":"captions.srt","credits":credits,"warnings":warnings,
              "caption_precision":"estimated phrase timings within measured scene durations"}
    result["provenance"] = [{"scene_index": i, "claim": scene["narration"],
                             "source_url": scene.get("source_url"), "verification": "unverified"}
                            for i, scene in enumerate(spec["scenes"])]
    if mastering is not None:
        result["audio_mastering"] = mastering
    result["research_verified"] = False
    result["caption_measured_scenes"] = measured_caption_scenes
    result["caption_timing_review"] = audit_captions(folder/"captions.srt", quality["duration"])
    if placement is not None:
        result["caption_placement_review"] = placement
    if measured_caption_scenes:
        result["caption_precision"] = "measured neural chunk boundaries where available; estimated within chunks and fallback scenes"
    result["narration_engine"] = spec["tts"]
    result["background_music"] = bool(music_root)
    result["visual_sources"] = visual_sources
    result["editorial_review"] = review_shots(visual_sources)
    result["quality_review"] = {"status": "unreviewed", "blockers": (["synthetic_preview_voice"] if spec["tts"] != "kokoro" else []) + (["placeholder_illustrations"] if any(v["kind"] == "editorial_illustration" for v in visual_sources) else [])}
    if mastering is not None and not (mastering.get("after") or {}).get("passes"):
        result["quality_review"]["blockers"].append("encoded_audio_gate_unverified_or_failed")
    audit_duplicates = not cloud_mode() and os.getenv("CREATOR_EXPORT_DUPLICATE_REVIEW") == "1"
    result["frame_motion_review"] = (review_export_motion(folder/"final.mp4", visual_sources, quality["duration"], audit_duplicates=audit_duplicates)
        if not cloud_mode() else {"status":"unavailable_in_pinned_cloud_profile","candidate_screen_fraction":None,"requires_human_review":True})
    if not cloud_mode() and not compact_mode() and os.getenv("CREATOR_EXPORT_FOOTAGE_REVIEW") == "1":
        from .export_footage_review import review_export_footage
        review = review_export_footage(folder/"final.mp4", visual_sources, spec["scenes"],
                                       handoff_entries, credits, verifier)
        result["export_footage_review"] = review
        if review["status"] not in ("sampled_pass", "not_applicable"):
            result["quality_review"]["blockers"].append("export_footage_review_incomplete_or_failed")
    if explainer_count or studio_count:
        result["quality_review"]["blockers"].append("hybrid_direction_unverified")
        result["hybrid_review"]={"status":"experimental_requires_human_review","native_generated_frames":explainer_frames,
                                 "styles":sorted({s["explainer_style"] for s in visual_sources if "explainer_style" in s}),
                                 "explainer_candidate_seconds":result["frame_motion_review"].get("explainer_candidate_seconds"),
                                 "studio_candidate_seconds":round(sum(row["candidate_seconds"] for shot,row in zip(visual_sources,result["frame_motion_review"].get("shots",[])) if shot.get("studio_motion_requested")),3) if studio_count else None,
                                 "studio_shots":sum(v.get("studio_motion_requested",False) for v in visual_sources),
                                 "alternative_decisions":[{"scene_index":v["scene_index"],**v["hybrid_alternative_decision"]} for v in visual_sources if "hybrid_alternative_decision" in v],
                                 "footage_alternative_decisions":[{"scene_index":v["scene_index"],**v["footage_alternative_decision"]} for v in visual_sources if "footage_alternative_decision" in v],
                                 "studio_screen_seconds":round(sum(v["duration_seconds"] for v in visual_sources if v.get("studio_motion_requested")),3),
                                 "semantic_verified":False,"requires_human_review":True}
    if continuous_original_motion or studio_count:
        result["continuity_review"] = review_original_continuity(folder/"final.mp4", visual_sources, quality["duration"])
    if audit_duplicates:
        result["duplicate_review"] = result["frame_motion_review"].pop("duplicate_review", {"status":"insufficient_evidence","requires_human_review":True})
    result["presentation_review"] = assess_presentation(visual_sources, narration_engine=spec["tts"],
                                                        frame_motion=result["frame_motion_review"],
                                                        continuity=result.get("continuity_review"),
                                                        duplicate_review=result.get("duplicate_review"))
    atomic_json(folder/"result.json",result)
    return result

