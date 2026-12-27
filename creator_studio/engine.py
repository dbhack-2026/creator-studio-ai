"""Single-user CPU renderer. No paid API calls."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import textwrap
from pathlib import Path
from urllib.parse import urlparse, urlsplit

import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps
from .quality import frame_duration, scene_filter, caption_filter, inspect_export, master_export_audio
from .limits import cloud_mode, stock_admit, storage_check, compact_mode
from .storycraft import caption_blocks, caption_text, scene_palette
from .visual_theme import static_palette
from .visual_plan import capabilities, selection_evidence
from .editorial import review_shots, assess_presentation
from .frame_motion import review_export_motion
from .continuity import original_playback, review_original_continuity
from .still_direction import requested_camera, camera_evidence, GATE_ZOOM
from . import detail_cut, broll, speech_beats, quantitative_direction, causal_direction, narration_asset, component_direction
from .motion_selection import MotionSelectionBudget, select_verified_interval, select_verified_reframe
from .semantic import SemanticVerifier, assess_image, requires_pixel_gate, assess_editorial_image, assess_editorial_clip
from .visuals import VISUALS, draw_illustration
from .motion_design import validate_graphic, draw_graphic, reveal_filter, draw_overlays, overlay_graph, render_adaptive_graphic
from .local_media import local_candidates
from .audio_mix import MASTER_FILTER, music_config, mix_filter
from . import commons, openverse, archive_media, pexels, web_handoff, commons_reference

ROOT = Path(os.getenv("CREATOR_DATA", "data")).resolve()
ROOT.mkdir(parents=True, exist_ok=True)
MAX_BYTES = 80 * 1024 * 1024
VOICES = {"af_heart", "am_michael", "bf_emma", "bm_george"}

def validate(spec: dict) -> dict:
    if not isinstance(spec, dict):
        raise ValueError("Project must be an object")
    if "schema_version" in spec:
        from .scene_contract import compile_plan
        return compile_plan(spec, validate)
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
    blocks = caption_blocks(text, duration=length)
    if not words:
        return [], index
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
    """Use measured speech chunk boundaries; estimate phrases only within each chunk."""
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

def card(path: Path, heading: str, title: str, size: tuple[int, int], number: int, visual: str = "auto", theme=None) -> None:
    w, h = size
    im = Image.new("RGB", size, "#101a30")
    draw = ImageDraw.Draw(im)
    # A project retains one visual identity rather than rotating colors every scene.
    base, gradient, accent, outline = static_palette(theme,scene_palette(1 + sum(title.encode("utf-8")) % 4))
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


def render(spec: dict, folder: Path, resolution: int = 1080, *, exclude_assets=(), layout_variant=None) -> dict:
    spec = validate(spec)
    if layout_variant is not None and (layout_variant not in ("asymmetric_statement_v1","opening_question_v1","closing_takeaway_v1") or cloud_mode() or spec["stock"] or len(spec["scenes"])!=1 or spec.get("direction_profile")!="integrated_v1"):
        raise ValueError("Layout variants require one offline local scene")
    if resolution not in (360,720,1080):
        raise ValueError("Unsupported resolution")
    if compact_mode() and (resolution != 360 or spec["stock"] or spec["tts"] != "espeak"):
        raise ValueError("Compact renders require 360p, offline eSpeak and no stock")
    if compact_mode() and (len(spec["scenes"]) > 4 or sum(len(s["narration"].split()) for s in spec["scenes"]) > 70):
        raise ValueError("Compact limit: 4 scenes and 70 words")
    folder = folder.resolve()
    folder.mkdir(parents=True, exist_ok=True)
    w,h = (resolution, resolution*16//9) if spec["format"]=="vertical" else (resolution*16//9,resolution)
    w,h = w//2*2,h//2*2
    entries, credits, warnings, segments, visual_sources = [], [], [], [], []
    cursor, index = 0.0, 1
    # Local clip assembly may reserve previously selected source identities.
    # This is a search preference, never a semantic or rights bypass.
    if (not isinstance(exclude_assets, (list, tuple)) or len(exclude_assets) > 60
            or any(not isinstance(v, str) or not v or len(v) > 2048 for v in exclude_assets)):
        raise ValueError("Invalid asset exclusions")
    if exclude_assets and cloud_mode():
        raise ValueError("Asset exclusions are local-only")
    used_stock = set(exclude_assets)
    motion_budget = MotionSelectionBudget(not cloud_mode() and os.getenv("CREATOR_MOTION_SELECTION")=="1")
    interval_selection = motion_budget.enabled and os.getenv("CREATOR_INTERVAL_SELECTION") == "1"
    reframe_selection = interval_selection and os.getenv("CREATOR_REFRAME_SELECTION") == "1"
    prefer_studio_motion = motion_budget.enabled and os.getenv("CREATOR_PREFER_STUDIO_MOTION") == "1"
    continuous_original_motion = not cloud_mode() and os.getenv("CREATOR_CONTINUOUS_ORIGINAL_MOTION") == "1"
    measured_caption_scenes = 0
    supplied_caption_scenes = 0
    detail_cut_budget = detail_cut.MAX_CUTS_PER_RENDER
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
    if spec['tts'] == 'kokoro' and any('narration_asset' not in s for s in spec['scenes']):
        from kokoro import KPipeline
        pipeline = KPipeline(lang_code=spec['voice'][0], device='cpu')
    for i, scene in enumerate(spec["scenes"], 1):
        scene_profile=spec.get("direction_profile") if scene.get("media_strategy")=="adaptive" else None
        if cloud_mode():
            storage_check(ROOT)
        audio = folder/f"voice-{i:02}.wav"
        def scene_speak(text, path):
            if pipeline is None:
                return speak(text, path, spec["tts"], spec["voice"])
            return speak(text, path, spec["tts"], spec["voice"], pipeline=pipeline)
        beat_evidence = None
        timings = None
        recording_evidence = None
        if "narration_asset" in scene:
            timings, recording_evidence = narration_asset.load(scene["narration_asset"], scene["narration"], audio)
        elif speech_beats.enabled(scene, scene_profile):
            timings, beat_evidence = speech_beats.synthesize(scene["narration"], audio, scene_speak, scene_profile)
        if timings is None:
            timings = scene_speak(scene["narration"], audio)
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
        adaptive = scene.get("media_strategy") == "adaptive"
        adaptive_attempts = 0
        photo_attempts = 0
        photo_fallback = None
        adaptive_route = adaptive_reason = None
        authored_graphic = graphic
        if adaptive:
            from .visual_strategy import route
            adaptive_route, adaptive_reason = route(scene, stock_enabled=spec["stock"],
                                                    verifier_available=verifier is not None, profile=scene_profile)
            if adaptive_route == "stock":
                graphic = None
            elif adaptive_route == "hybrid":
                graphic = {k:v for k,v in graphic.items() if k != "motion"}
                graphic["placement"] = "overlay"
        provided_evidence = None
        if scene.get("media_strategy") == "provided_image":
            from .visual_asset import load
            visual = folder/f"provided-{i:02}.png"
            provided_evidence = load(scene["visual_asset"], visual, (w,h))
            use_photo = True
            asset_identity = "provided:" + provided_evidence["sha256"]
        overlay_requested = bool(graphic and graphic.get("placement") == "overlay")
        if (not graphic or overlay_requested) and spec["stock"] and scene["query"]:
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
                    commons_video=(lambda q: verified_search.discover(q, scene["narration"], subject=scene.get("subject"),
                        action=scene.get("action", ""), setting=scene.get("setting", ""),
                        future_shots=len(spec["scenes"])-i, defer_retry=True)) if verified_search is not None else (commons.discover_licensed_video if license_discovery else commons.discover_video),
                    commons_video_retry=(lambda q: verified_search.retry(q, scene["narration"], subject=scene.get("subject"),
                        action=scene.get("action", ""), setting=scene.get("setting", ""),
                        future_shots=len(spec["scenes"])-i)) if verified_search is not None else None,
                    commons_photo=commons.discover_licensed if license_discovery else commons.discover,
                    license_first=license_discovery,
                    archive_video=archive_media.discover, openverse_photo=openverse.discover,
                    studio=(lambda q: local_candidates(Path(studio_root), q)) if studio_root else None,
                    studio_motion=(lambda q: preferred_studio_motion(studio_root, q, length, (w,h), motion_budget)) if studio_root and prefer_studio_motion else None,
                    local=(lambda q: local_candidates(Path(local_root), q)) if local_root else None)
                providers = [step.discover for step in plan if not (adaptive and authored_graphic.get("motion") and step.kind == "image")]
                if exact_references is not None:
                    providers.insert(0, lambda: exact_references.discover(scene["query"],scene["narration"]))
                if handoff_entries:
                    providers.insert(0, lambda: web_handoff.candidates(handoff_entries, scene["query"], scene["narration"]))
                previous = visual_sources[-1].get("composition_id") if visual_sources else None
                for match in iter_stock_candidates(providers, used_stock, length, previous, stop_after_provider=lambda: deferred is not None):
                    if adaptive:
                        # Separate bounded photo and moving-media budgets. Keep
                        # an admitted still in reserve while looking for actual footage.
                        is_image = match.get("kind") == "image"
                        if adaptive_attempts >= 6 and (photo_fallback is not None or photo_attempts >= 3):
                            break
                        if is_image:
                            if authored_graphic.get("motion"):
                                continue
                            if deferred is not None or photo_fallback is not None or photo_attempts >= 3:
                                continue
                            photo_attempts += 1
                        else:
                            if adaptive_attempts >= 6:
                                continue
                            adaptive_attempts += 1
                        if not requires_pixel_gate(match) or (is_image and match.get("license") == "original"):
                            continue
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
                                if adaptive:
                                    photo = ImageOps.exif_transpose(photo)
                                    # Account for the actual delivered crop, not the
                                    # source dimensions that may be mostly discarded.
                                    cropped_width = min(photo.width, photo.height * w / h)
                                    cropped_height = min(photo.height, photo.width * h / w)
                                    if min(cropped_width / w, cropped_height / h) < .70:
                                        raise ValueError("Image crop resolution too low")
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
                    if adaptive and (semantic_evidence or {}).get("accepted") is not True:
                        visual.unlink(missing_ok=True)
                        continue
                    if adaptive and match.get("kind") == "image":
                        # The still is useful context, not a demonstrated action.
                        # Do not spend its credit/identity until selection.
                        backup = folder/f"photo-fallback-{i:02}.png"
                        visual.replace(backup)
                        photo_fallback = (backup, match, semantic_evidence)
                        if adaptive_attempts >= 6:
                            break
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
                if adaptive and photo_fallback is not None:
                    backup, photo_match, photo_evidence = photo_fallback
                    if selected_match is None:
                        selected_match, semantic_evidence = photo_match, photo_evidence
                        visual = folder/f"photo-{i:02}.png"
                        backup.replace(visual)
                    else:
                        backup.unlink(missing_ok=True)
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
                    warnings.append(f"Scene {i}: no unused usable stock footage; " + ("using authored alternative" if adaptive else "using title card"))
            except Exception as exc:
                warnings.append(f"Scene {i}: stock unavailable ({type(exc).__name__}); " + ("using authored alternative" if adaptive else "using title card"))
        if adaptive and adaptive_route in ("stock", "hybrid") and not (use_stock or use_photo):
            adaptive_route, adaptive_reason = "original_graphic", "no_admitted_moving_media"
            graphic, overlay_requested = authored_graphic, False
            selected_match = semantic_evidence = asset_identity = asset_subject = motion_selection = interval_evidence = None
        elif adaptive and adaptive_route in ("stock", "hybrid"):
            if use_photo:
                adaptive_route = "photo_explainer" if overlay_requested else "photo_context"
                adaptive_reason = "admitted_still_no_moving_media"
            else:
                adaptive_reason = "admitted_moving_media"
        reveal = ""
        annotations = []
        graphic_beats = {}
        if overlay_requested and (use_stock or use_photo):
            if adaptive:
                try:
                    annotations = draw_overlays(folder, graphic, scene["narration"], spec["title"], (w,h), font, length, i, chunks=timings, timing_evidence=graphic_beats,theme=spec.get("visual_theme"))
                except (ValueError, OSError):
                    annotations = []
                if len(annotations) != len(graphic["labels"]):
                    # Incomplete annotations must not be counted as hybrid.
                    adaptive_route, adaptive_reason = "original_graphic", "annotations_unavailable"
                    graphic, overlay_requested, annotations = authored_graphic, False, []
                    if asset_identity is not None:
                        used_stock.discard(asset_identity)
                        credits.pop()
                    use_stock = use_photo = selected_original = selected_studio = False
                    selected_match = semantic_evidence = asset_identity = asset_subject = motion_selection = interval_evidence = None
                    source_start = 0.
            else:
                annotations = draw_overlays(folder, graphic, scene["narration"], spec["title"], (w,h), font, length, i, chunks=timings, timing_evidence=graphic_beats,theme=spec.get("visual_theme"))
        elif overlay_requested:
            warnings.append(f"Scene {i}: annotation omitted; no relevant underlying media")
        animated_graphic = None
        cinematic_evidence = None
        video_evidence = None
        if scene.get("media_strategy") == "provided_video":
            from .video_asset import load as load_video
            visual = folder/f"provided-video-{i:02}.mp4"
            video_evidence = load_video(scene["video_asset"], visual, (w,h), length, run)
            use_stock = True
            animated_graphic = "provided_motion_video"
            asset_identity = "video:" + video_evidence["sha256"]
        if scene.get("media_strategy") == "cinematic_scene":
            from .cinematic_scene import render as render_cinematic, identity as cinematic_identity
            visual = folder/f"cinematic-{i:02}.mp4"
            cinematic_evidence = render_cinematic(visual, (w,h), length, scene["cinematic_scene"], run)
            use_stock = True  # feed real video frames through existing segment path
            animated_graphic = "full_frame_animated_3d_scene"
            asset_identity = cinematic_identity(scene["cinematic_scene"])
        if provided_evidence is not None and scene["visual_asset"].get("motion"):
            from .image_motion import render as render_image_motion
            motion_output = folder / f"provided-motion-{i:02}.mp4"
            provided_evidence["motion"] = render_image_motion(
                visual, motion_output, (w,h), length, scene["visual_asset"]["motion"])
            visual = motion_output
            animated_graphic = ("provided_image_layered_motion" if provided_evidence["motion"].get("effect")=="layered_scene"
                                else "provided_image_region_motion")
        render_evidence = {}
        if graphic and not overlay_requested and (adaptive or graphic.get("motion")):
            visual = folder/f"graphic-{i:02}.mp4"
            animated_graphic = render_adaptive_graphic(visual, graphic, scene["narration"],
                spec["title"], scene.get("visual_goal", "explain_process"), (w,h), font, length, run, render_evidence, chunks=timings, timing_evidence=graphic_beats,
                comparison=quantitative_direction.plan(scene, scene_profile),
                causal=causal_direction.plan(scene, scene_profile),
                components=component_direction.plan(scene, scene_profile),
                direction_profile=scene_profile,theme=spec.get("visual_theme"),
                pacing_style=spec.get("pacing_style") if adaptive else None,
                layout_variant=layout_variant if adaptive else None)
        elif graphic and not overlay_requested:
            visual = folder/f"graphic-{i:02}.png"
            background, regions = draw_graphic(visual, graphic, scene["narration"], spec["title"], scene["heading"], (w,h), font, seconds=length, chunks=timings, timing_evidence=graphic_beats,theme=spec.get("visual_theme"))
            reveal = reveal_filter(background, regions, length)
        elif not (use_stock or use_photo):
            visual = folder/f"card-{i:02}.png"
            card(visual, scene["heading"], spec["title"], (w,h), i, scene["visual"],
                 **({"theme":spec["visual_theme"]} if spec.get("visual_theme") else {}))
        fallback_style = VISUALS[(i-1) % len(VISUALS)] if scene["visual"] == "auto" else scene["visual"]
        visual_sources.append({**selection_evidence(selected_match, fallback_style=fallback_style), "semantic_evidence": semantic_evidence, "query": scene["query"], "asset_subject": asset_subject if isinstance(asset_subject, str) else None, "asset_identity": asset_identity, "scene_index": i-1, "animated_3d": bool(use_stock and selected_studio), "kind": "original_3d" if (use_photo or use_stock) and selected_studio else "original_illustration" if use_photo and selected_original else "stock_footage" if use_stock else "licensed_photo" if use_photo else "editorial_illustration"})
        if provided_evidence is not None:
            visual_sources[-1].update(kind="provided_original_image", asset_provider="operator_handoff", asset_license="original",
                composition_method=animated_graphic or "provided_image_camera", composition_id="provided:"+provided_evidence["sha256"],
                provided_visual=provided_evidence, subject_motion_verified=False, still_context_only=not bool(provided_evidence.get("motion")))
            if (provided_evidence.get("motion") or {}).get("cut_seconds") is not None:
                visual_sources[-1]["authored_cut_seconds"] = provided_evidence["motion"]["cut_seconds"]
        if video_evidence is not None:
            visual_sources[-1].update(kind="provided_motion_video", asset_provider="operator_video_handoff",
                asset_license="operator_attested_authorized", composition_method=animated_graphic,
                composition_id=asset_identity, provided_video=video_evidence, subject_motion_verified=False)
        if cinematic_evidence is not None:
            visual_sources[-1].update(kind="original_3d", asset_provider="local_cinematic_scene",
                asset_license="original", animated_3d=True, composition_method=animated_graphic,
                composition_id=asset_identity, cinematic_scene=cinematic_evidence,
                authored_cut_seconds=cinematic_evidence["cut_seconds"], subject_motion_verified=False)
        if motion_selection is not None:
            visual_sources[-1]["motion_selection"]={**motion_selection,"alternatives_attempted":alternatives}
        crop_anchor = (semantic_evidence or {}).get("crop_anchor",.5) if use_stock else .5
        if crop_anchor != .5:
            visual_sources[-1]["source_crop_anchor"]=crop_anchor
        if interval_evidence is not None:
            visual_sources[-1].update(source_start_seconds=source_start,
                source_edit_seconds=length, source_interval_attempts=interval_evidence)
        still_camera = ("fixed" if provided_evidence.get("motion") else provided_evidence["camera"]) if provided_evidence is not None else None
        if adaptive and use_photo:
            requested, reason = requested_camera(scene, length, bool(annotations))
            tight_crop = None
            if requested != "fixed":
                # The base-aspect crop already passed semantic admission. Check
                # the tight end of the proposed centered camera move as well.
                try:
                    with Image.open(visual) as photo:
                        base = verification_crop(photo, w, h)
                        bw, bh = base.size
                        dx, dy = (bw-bw/GATE_ZOOM)/2, (bh-bh/GATE_ZOOM)/2
                        close = base.crop((round(dx), round(dy), bw-round(dx), bh-round(dy)))
                        tight_crop = assess_editorial_image(close, scene["query"], scene["narration"], verifier)
                except (OSError, ValueError):
                    tight_crop = {"accepted": False, "reason": "tight_crop_unavailable"}
            direction = camera_evidence(requested, reason, tight_crop)
            still_camera = direction["mode"]
            visual_sources[-1].update(
                composition_method="verified_still_camera_motion" if still_camera != "fixed" else "verified_still_fixed",
                still_camera=direction, subject_motion_verified=False, still_context_only=True)
        if graphic and not overlay_requested:
            visual_sources[-1].update(kind="original_motion_graphic", asset_provider="original_motion_graphic",
                composition_id="graphic:" + (animated_graphic or graphic["layout"]) +
                    (":" + render_evidence["schematic_model_actual"]
                     if render_evidence.get("schematic_model_actual") not in (None,"generic") else ""),
                composition_method=animated_graphic or "authored_layout",
                graphic_labels=graphic["labels"], graphic_source_url=scene.get("source_url"),
                graphic_timing=graphic_beats.get("method", "estimated_narration_word_offsets"),
                graphic_beat_schedule=graphic_beats, graphic_claim_verification="unverified")
        if "layout_variant" in render_evidence:
            visual_sources[-1]["layout_variant"]=render_evidence["layout_variant"]
            visual_sources[-1]["composition_id"]+=":"+render_evidence["layout_variant"]
        if "narrative_bookend" in render_evidence:
            visual_sources[-1]["narrative_bookend"]=render_evidence["narrative_bookend"]
        if "pacing_direction" in render_evidence:
            visual_sources[-1]["pacing_direction"] = render_evidence["pacing_direction"]
        if "quantitative_direction" in render_evidence:
            visual_sources[-1]["quantitative_direction"] = render_evidence["quantitative_direction"]
        if "component_direction" in render_evidence:
            visual_sources[-1]["component_direction"] = render_evidence["component_direction"]
        if "causal_direction" in render_evidence:
            visual_sources[-1]["causal_direction"] = render_evidence["causal_direction"]
        if animated_graphic and animated_graphic.startswith("schematic_"):
            visual_sources[-1].update(schematic_motion=graphic["motion"], schematic_is_abstract=True,
                subject_motion_verified=False, **render_evidence)
        if overlay_requested:
            visual_sources[-1].update(annotation_status="rendered" if annotations else "omitted_no_media_or_duration",
                annotation_labels=graphic["labels"], annotation_timing=graphic_beats.get("method", "estimated_narration_word_offsets"),
                annotation_beat_schedule=graphic_beats,
                annotation_source_url=scene.get("source_url"))
        internal_cut = None
        secondary = None
        broll_file = folder/f"broll-{i:02}.mp4"
        if (adaptive and use_stock and not selected_original and not overlay_requested
                and (semantic_evidence or {}).get("accepted") is True and verifier is not None
                and crop_anchor == .5 and not cloud_mode() and detail_cut_budget > 0):
            proposed = detail_cut.cut_plan(scene["narration"], timings, length)
            if proposed:
                detail_cut_budget -= 1
                # Verify crop and clause on the actual portion that will be
                # displayed; never replace verified footage with an unchecked cut.
                frame = folder/f"detail-verify-{i:02}.png"
                try:
                    source_seconds = duration(visual)
                    if source_seconds < source_start+length+.05:
                        raise ValueError("Source cannot provide full non-looped edit")
                    if os.getenv("CREATOR_LOCAL_BROLL")=="1" and os.getenv("CREATOR_LOCAL_MEDIA"):
                        secondary=broll.select_local(os.getenv("CREATOR_LOCAL_MEDIA"),visual,broll_file,
                            scene,proposed,length,(w,h),used_stock,run,verification_crop,
                            lambda frames,query,phrase: assess_editorial_clip(frames,query,phrase,verifier))
                    if (not secondary and verified_search is not None
                            and os.getenv("CREATOR_COMMONS")=="1" and os.getenv("CREATOR_COMMONS_BROLL")=="1"):
                        secondary=broll.select_commons(verified_search,visual,broll_file,
                            scene,proposed,length,(w,h),used_stock,run,verification_crop,
                            lambda frames,query,phrase: assess_editorial_clip(frames,query,phrase,verifier),
                            future_shots=len(spec["scenes"])-i)
                    if secondary:
                        proposed.update(method="measured_verified_broll",source_count=2,
                                        secondary_asset=secondary)
                        proposed.pop("zoom",None)
                        internal_cut=proposed
                    if not internal_cut:
                        probe=json.loads(run(["ffprobe","-v","error","-select_streams","v:0",
                            "-show_entries","stream=width,height","-of","json",str(visual)],timeout=10))
                        dims=probe["streams"][0]
                        if not (0<dims["width"]<=4096 and 0<dims["height"]<=4096):
                            raise ValueError("Detail source geometry unsupported")
                        frames = []
                        for fraction in (.15,.5,.85):
                            at = source_start+proposed["cut_seconds"]+(length-proposed["cut_seconds"])*fraction
                            run(["ffmpeg","-y","-v","error","-ss",f"{at:.6f}","-i",str(visual),
                                 "-frames:v","1","-threads","1",str(frame)],timeout=15)
                            with Image.open(frame) as photo:
                                if not detail_cut.enough_resolution(*photo.size,w,h):
                                    raise ValueError("Detail source too small")
                                base=verification_crop(photo,w,h)
                                bw,bh=base.size
                                dx,dy=(bw-bw/detail_cut.GATE_ZOOM)/2,(bh-bh/detail_cut.GATE_ZOOM)/2
                                frames.append(base.crop((round(dx),round(dy),bw-round(dx),bh-round(dy))))
                            frame.unlink(missing_ok=True)
                        evidence=assess_editorial_clip(frames,scene["query"],proposed["detail_phrase"],verifier)
                        proposed["detail_semantic_evidence"]=evidence
                        if evidence.get("accepted") is True:
                            internal_cut=proposed
                        else:
                            proposed["reason"]="detail_semantics_rejected"
                except (OSError,ValueError,RuntimeError,KeyError,IndexError,subprocess.SubprocessError):
                    proposed["reason"]="detail_evidence_unavailable"
                finally:
                    frame.unlink(missing_ok=True)
                visual_sources[-1]["internal_edit"]={**proposed,"applied":internal_cut is not None}
                if internal_cut:
                    visual_sources[-1]["authored_cut_seconds"]=internal_cut["cut_seconds"]
                    previous_composition_method=visual_sources[-1]["composition_method"]
                    visual_sources[-1]["composition_method"]="verified_broll_cut" if secondary else "verified_context_detail_cut"
        if "sound_cues" in scene:
            from .sound_cues import mix
            mixed=folder/f"sound-mix-{i:02}.wav"
            visual_sources[-1]["sound_cue_evidence"]=mix(audio,mixed,scene["sound_cues"],length,
                motion=(scene.get("visual_asset") or {}).get("motion"),
                receipt=(provided_evidence or {}).get("motion"))
            audio=mixed
        segment = folder/f"segment-{i:02}.mp4"
        # A selected shifted interval fits entirely inside its source. Never
        # silently loop to an unverified part of the clip after the seek.
        playback_filter = ""
        if use_stock and selected_studio and continuous_original_motion:
            source_seconds = duration(visual)
            playback_filter, playback = original_playback(source_seconds, length)
            visual_sources[-1]["playback_plan"] = playback
            inputs = ["-i",str(visual)]
        elif animated_graphic:
            inputs = ["-i",str(visual)]
        elif internal_cut:
            inputs = ["-ss",f"{source_start:.6f}","-i",str(visual)]
            if secondary:
                inputs += ["-protocol_whitelist","file,pipe","-i",str(broll_file)]
        elif use_stock and source_start > 0:
            inputs = ["-ss",f"{source_start:.6f}","-i",str(visual)]
        elif use_stock:
            inputs = ["-stream_loop","-1","-i",str(visual)]
        else:
            inputs = ["-loop","1","-framerate","30","-i",str(visual)]
        vf = (playback_filter + "," if playback_filter else "") + scene_filter(w, h, animated=not use_stock and (not graphic or overlay_requested), variant=(i-1)%4, seconds=length, crop_anchor=crop_anchor, still_camera=still_camera) + reveal
        baseline_vf = vf
        if internal_cut:
            vf = detail_cut.detail_filter(w,h,internal_cut["cut_seconds"],length)
        annotation_inputs = [arg for path, *_ in annotations for arg in ("-i", str(path))]
        video_args = (["-filter_complex_threads","1","-filter_complex",overlay_graph(vf,annotations),"-map","[vout]"]
                      if annotations else ["-map","0:v:0","-vf",vf])
        if secondary and internal_cut:
            video_args=["-filter_complex_threads","1","-filter_complex",broll.edit_filter(w,h,internal_cut["cut_seconds"],length),"-map","[vout]"]
        def encode_segment(visual_inputs, visual_args, audio_index=1):
            run(["ffmpeg","-y","-v","error","-filter_threads","1",*visual_inputs,"-i",str(audio),*annotation_inputs,
                 *visual_args,"-map",f"{audio_index}:a:0","-af","apad","-t",f"{length:.6f}","-c:v","libx264","-preset","veryfast",
                 "-threads","1" if compact_mode() else "2","-crf","23","-c:a","aac","-ar","48000","-ac","1",str(segment)], timeout=240)
        try:
            encode_segment(inputs,video_args,2 if secondary and internal_cut else 1)
            if internal_cut:
                from .audio_mix import video_stream_timing
                measured_video=video_stream_timing(segment)
                if (measured_video["frames"] != round(length*30)
                        or abs(measured_video["duration_seconds"]-length)>1/30):
                    raise RuntimeError("Detail cut video timing mismatch")
                visual_sources[-1]["internal_edit"]["video_timing"]=measured_video
                if secondary:
                    credits.append(secondary["credit"])
                    used_stock.add(secondary["asset_identity"])
                    visual_sources[-1]["secondary_asset_identity"]=secondary["asset_identity"]
        except (RuntimeError,subprocess.SubprocessError,KeyError,ValueError,IndexError):
            if not internal_cut:
                raise
            # A failed optional edit must not discard an already admitted clip.
            segment.unlink(missing_ok=True)
            visual_sources[-1]["internal_edit"].update(applied=False,reason="broll_encode_failed" if secondary else "detail_encode_failed",source_count=1)
            if secondary:
                attempted=visual_sources[-1]["internal_edit"].pop("secondary_asset")
                visual_sources[-1]["internal_edit"]["attempted_secondary_asset"]=attempted
            visual_sources[-1].pop("authored_cut_seconds")
            visual_sources[-1]["composition_method"]=previous_composition_method
            baseline_inputs=(
                ["-ss",f"{source_start:.6f}","-i",str(visual)] if source_start>0
                else ["-stream_loop","-1","-i",str(visual)])
            encode_segment(baseline_inputs,["-map","0:v:0","-vf",baseline_vf])
        broll_file.unlink(missing_ok=True)
        segments.append(segment.name)
        actual = duration(segment)
        visual_sources[-1]["duration_seconds"] = actual
        if spec.get("visual_theme"):
            source=visual_sources[-1]
            # Real footage and native 3D materials are intentionally not recolored.
            graphics_themed = source["kind"] in ("original_motion_graphic","editorial_illustration") and source.get("schematic_render_actual")!="studio_3d"
            source["visual_theme"]={"id":spec["visual_theme"],"caption_style_applied":True,
                                    "generated_graphics_applied":graphics_themed or bool(annotations),
                                    "media_recolored":False}
        if beat_evidence is not None:
            visual_sources[-1]["speech_beat_evidence"] = beat_evidence
        if recording_evidence is not None:
            visual_sources[-1]["narration_asset_evidence"] = recording_evidence
        visual_sources[-1]["narration_engine"] = "recorded" if recording_evidence else spec["tts"]
        if "schema_version" in spec:
            kind = visual_sources[-1]["kind"]
            if adaptive:
                from .visual_strategy import evidence
                fulfilled = (kind == "original_motion_graphic" if adaptive_route == "original_graphic"
                             else kind == ("licensed_photo" if adaptive_route in ("photo_context", "photo_explainer") else "stock_footage")
                             and (semantic_evidence or {}).get("accepted") is True
                             and (adaptive_route not in ("hybrid", "photo_explainer") or len(annotations) == len(graphic["labels"])))
                visual_sources[-1].update(evidence(scene["visual_goal"], adaptive_route, adaptive_reason,
                    adaptive_attempts, photo_attempts))
            elif scene["media_strategy"] == "provided_video":
                fulfilled = kind == "provided_motion_video" and video_evidence is not None
            elif scene["media_strategy"] == "cinematic_scene":
                fulfilled = kind == "original_3d" and cinematic_evidence is not None
            elif scene["media_strategy"] == "provided_image":
                fulfilled = kind == "provided_original_image" and provided_evidence is not None
            else:
                fulfilled = (kind == "original_motion_graphic" if scene["media_strategy"] == "original_graphic"
                             else kind in ("stock_footage", "licensed_photo"))
            visual_sources[-1].update(
                scene_id=scene["scene_id"], requested_media=scene["media_strategy"],
                requested_subject=scene["subject"], requested_action=scene["action"],
                requested_setting=scene["setting"], media_request_fulfilled=fulfilled,
                start_seconds=round(cursor, 6), segment=segment.name)
        part, index, measured = timed_captions(scene["narration"], timings, cursor, actual, index)
        measured_caption_scenes += int(measured and recording_evidence is None)
        supplied_caption_scenes += int(measured and recording_evidence is not None)
        entries.extend(part)
        cursor += actual
    (folder/"captions.srt").write_text("\n".join(entries),encoding="utf-8")
    (folder/"concat.txt").write_text("".join(f"file '{name}'\n" for name in segments),encoding="utf-8")
    run(["ffmpeg","-y","-v","error","-f","concat","-safe","1","-i","concat.txt","-c","copy","joined.mp4"],cwd=folder)
    music_root = os.getenv("CREATOR_LOCAL_MUSIC") if not cloud_mode() else None
    audio_input = []
    audio_filter = ["-af",MASTER_FILTER]
    if music_root:
        music, credit = music_config(music_root)
        audio_input = ["-stream_loop","-1","-i",str(music)]
        audio_filter = ["-filter_complex",mix_filter(duration(folder/"joined.mp4")),"-map","0:v:0","-map","[out]"]
        credits.append({**credit,"kind":"music"})
    # libass burns phrase captions into final export. SRT is also retained separately.
    run(["ffmpeg","-y","-v","error","-filter_threads","1","-i","joined.mp4",*audio_input,"-vf",
         caption_filter(h>w,theme=spec.get("visual_theme")),
         "-c:v","libx264","-threads","1" if compact_mode() else "2","-preset","veryfast","-crf","22",
         *audio_filter,"-c:a","aac","-ar","48000","-ac","1",
         "-movflags","+faststart","final.mp4"],cwd=folder,timeout=600)
    audio_mastering = master_export_audio(folder/"final.mp4", w, h)
    if not audio_mastering["after"]["passes"]:
        warnings.append("Encoded audio did not pass mastering acceptance")
    quality = inspect_export(folder/"final.mp4", w, h)
    result = {"duration":quality["duration"],"width":w,"height":h,"quality":quality,
              "video":"final.mp4","captions":"captions.srt","credits":credits,"warnings":warnings,
              "audio_mastering":audio_mastering,
              "caption_precision":"estimated phrase timings within measured scene durations"}
    result["provenance"] = [{"scene_index": i, "claim": scene["narration"],
                             "source_url": scene.get("source_url"), "verification": "unverified"}
                            for i, scene in enumerate(spec["scenes"])]
    if "schema_version" in spec:
        result["scene_contract_version"] = spec["schema_version"]
        result["scene_contract_review"] = {
            "all_media_requests_fulfilled": all(s["media_request_fulfilled"] for s in visual_sources),
            "semantic_fidelity_verified": False,
            "timing": "measured encoded scene durations",
            "segment_retention": "local intermediates may be removed by cloud cleanup"}
    result["research_verified"] = False
    result["caption_measured_scenes"] = measured_caption_scenes
    result["caption_operator_timed_scenes"] = supplied_caption_scenes
    if measured_caption_scenes:
        result["caption_precision"] = "measured speech chunk boundaries where available; estimated within chunks and fallback scenes"
    voice_engines = {v["narration_engine"] for v in visual_sources}
    actual_engine = next(iter(voice_engines)) if len(voice_engines) == 1 else "mixed"
    if "recorded" in voice_engines:
        result["caption_precision"] = "operator-supplied phrase boundaries where provided; otherwise estimated; no verified word alignment"
    result["narration_engine"] = actual_engine
    result["background_music"] = bool(music_root)
    result["visual_sources"] = visual_sources
    from .studio_schematic import review_studio_look
    result["studio_look_review"] = review_studio_look(visual_sources)
    result["editorial_review"] = review_shots(visual_sources)
    result["quality_review"] = {"status": "unreviewed", "blockers": (["synthetic_preview_voice"] if "espeak" in voice_engines else []) + (["recorded_voice_unreviewed"] if "recorded" in voice_engines else []) + (["placeholder_illustrations"] if any(v["kind"] == "editorial_illustration" for v in visual_sources) else [])}
    result["frame_motion_review"] = (review_export_motion(folder/"final.mp4", visual_sources, quality["duration"])
        if not cloud_mode() else {"status":"unavailable_in_pinned_cloud_profile","candidate_screen_fraction":None,"requires_human_review":True})
    if continuous_original_motion:
        result["continuity_review"] = review_original_continuity(folder/"final.mp4", visual_sources, quality["duration"])
    result["presentation_review"] = assess_presentation(visual_sources, narration_engine=actual_engine,
                                                        frame_motion=result["frame_motion_review"],
                                                        continuity=result.get("continuity_review"))
    atomic_json(folder/"result.json",result)
    return result



