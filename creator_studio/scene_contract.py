"""Versioned, topic-independent, declarative scene input. No execution or URLs."""
from __future__ import annotations

import re
from .visual_strategy import GOALS
from .direction_profile import validate_profile
from .narration_asset import validate_asset
from .visual_asset import validate_asset as validate_visual_asset
from .video_asset import validate_asset as validate_video_asset
from .cinematic_scene import validate_direction as validate_cinematic_scene
from .assembly_direction import validate_style
from .visual_theme import validate_theme
from .pacing_direction import validate_pacing
from .quality_recovery import validate_recovery
from .production_profile import expand
from .sound_cues import validate_cues

PROJECT_FIELDS = {"schema_version", "title", "format", "voice", "tts", "stock", "scenes", "direction_profile", "assembly_style", "visual_theme", "pacing_style", "quality_profile", "production_profile"}
SCENE_FIELDS = {"scene_id", "narration", "heading", "subject", "action", "setting",
                "media_strategy", "graphic", "query", "visual", "visual_goal", "narration_asset", "visual_asset", "cinematic_scene", "sound_cues", "video_asset"}


def _text(value, field, maximum, required=True):
    if not isinstance(value, str) or any(ord(c) < 32 for c in value):
        raise ValueError(f"{field} must be text without control characters")
    value = " ".join(value.split())
    if len(value) > maximum or (required and not value):
        raise ValueError(f"Invalid {field} length")
    return value


def compile_plan(plan, validate_legacy):
    """Normalize v1 and delegate all existing rendering constraints to the engine.

    Idempotent: queued jobs may validate their persisted normalized plan again.
    """
    if not isinstance(plan, dict) or set(plan) - PROJECT_FIELDS:
        raise ValueError("Unknown scene plan fields")
    if type(plan.get("schema_version")) is not int or plan["schema_version"] != 1:
        raise ValueError("Unsupported scene plan version")
    if type(plan.get("stock", False)) is not bool:
        raise ValueError("stock must be a boolean")
    plan = expand(plan)
    profile = validate_profile(plan.get("direction_profile"))
    assembly_style = validate_style(plan.get("assembly_style"))
    theme = validate_theme(plan.get("visual_theme"))
    pacing = validate_pacing(plan.get("pacing_style"))
    recovery = validate_recovery(plan.get("quality_profile"))
    title = _text(plan.get("title"), "title", 160)
    for key, default, allowed in (
        ("format", "vertical", ("vertical", "landscape")),
        ("voice", "bm_george", ("af_heart", "am_michael", "bf_emma", "bm_george")),
        ("tts", "espeak", ("espeak", "kokoro")),
    ):
        if plan.get(key, default) not in allowed:
            raise ValueError(f"Unsupported {key}")
    scenes = plan.get("scenes")
    if not isinstance(scenes, list) or not 1 <= len(scenes) <= 30:
        raise ValueError("Provide 1–30 scenes")
    ids, metadata, legacy_scenes = set(), [], []
    for scene in scenes:
        if not isinstance(scene, dict) or set(scene) - SCENE_FIELDS:
            raise ValueError("Unknown scene fields")
        identity = scene.get("scene_id")
        if not isinstance(identity, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", identity) or identity in ids:
            raise ValueError("Each scene_id must be unique and contain only letters, digits, hyphens or underscores")
        ids.add(identity)
        subject = _text(scene.get("subject"), "subject", 60)
        action = _text(scene.get("action"), "action", 35)
        setting = _text(scene.get("setting"), "setting", 23)
        strategy = scene.get("media_strategy")
        if strategy not in ("stock", "original_graphic", "adaptive", "provided_image", "cinematic_scene", "provided_video"):
            raise ValueError("Unsupported media_strategy")
        query = f"{subject} {action} {setting}" if strategy in ("stock", "adaptive") else ""
        if strategy != "adaptive" and "visual_goal" in scene:
            raise ValueError("visual_goal requires adaptive strategy")
        if scene.get("query", query) != query or scene.get("visual", "auto") != "auto":
            raise ValueError("Query and visual are compiler-managed")
        raw = {"narration": _text(scene.get("narration"), "narration", 350),
               "heading": _text(scene.get("heading", ""), "heading", 100, False),
               "query": query, "visual": "auto"}
        if strategy != "cinematic_scene" and "cinematic_scene" in scene:
            raise ValueError("Cinematic direction requires cinematic_scene strategy")
        if strategy != "provided_video" and "video_asset" in scene:
            raise ValueError("Video asset requires provided_video strategy")
        if strategy == "provided_video":
            if "graphic" in scene or "visual_asset" in scene or "video_asset" not in scene:
                raise ValueError("Provided video requires exact video asset and no other visual")
        elif strategy == "cinematic_scene":
            if "graphic" in scene or "visual_asset" in scene or "cinematic_scene" not in scene:
                raise ValueError("Cinematic scene requires explicit direction and no other visual")
        elif strategy == "provided_image":
            if "graphic" in scene or "visual_asset" not in scene:
                raise ValueError("Provided image requires an exact visual asset and no graphic")
        elif "visual_asset" in scene:
            raise ValueError("Visual asset requires provided_image strategy")
        elif strategy == "stock":
            if not plan.get("stock", False) or scene.get("graphic") is not None:
                raise ValueError("Stock scene requires stock opt-in and no standalone graphic")
        else:
            graphic = scene.get("graphic")
            if not isinstance(graphic, dict) or graphic.get("placement", "standalone") != "standalone":
                raise ValueError("Original graphic requires a standalone graphic")
            raw["graphic"] = graphic
        goal = None
        if strategy == "adaptive":
            goal = scene.get("visual_goal")
            if goal not in GOALS:
                raise ValueError("Adaptive scene requires a supported visual_goal")
            if goal == "compare" and graphic.get("layout") != "comparison":
                raise ValueError("Comparison goal requires a comparison graphic")
            if goal == "explain_process" and graphic.get("layout") != "sequence":
                raise ValueError("Process goal requires a sequence graphic")
        legacy_scenes.append(raw)
        validated_visual=validate_visual_asset(scene["visual_asset"]) if strategy=="provided_image" else None
        report=(validated_visual or {}).get("motion",{}).get("semantic_map")
        if report and report["scene_id"]!=identity:
            raise ValueError("Semantic map must match its scene ID")
        metadata.append(dict(scene_id=identity, subject=subject, action=action,
                             setting=setting, media_strategy=strategy,
                             **({"visual_goal": goal} if goal is not None else {}),
                             **({"visual_asset": validated_visual} if strategy == "provided_image" else {}),
                             **({"video_asset": validate_video_asset(scene["video_asset"])} if strategy == "provided_video" else {}),
                             **({"cinematic_scene": validate_cinematic_scene(scene["cinematic_scene"])} if strategy == "cinematic_scene" else {}),
                             **({"sound_cues": validate_cues(scene["sound_cues"],(validated_visual or {}).get("motion",{}))} if "sound_cues" in scene else {}),
                             **({"narration_asset": validate_asset(scene["narration_asset"], raw["narration"])}
                                if "narration_asset" in scene else {})))
    legacy = validate_legacy({**{k: v for k, v in plan.items() if k not in ("schema_version", "scenes", "direction_profile", "assembly_style", "visual_theme", "pacing_style", "quality_profile", "production_profile")},
                              "title": title, "scenes": legacy_scenes})
    for scene, meta in zip(legacy["scenes"], metadata):
        scene.update(meta)
    return {"schema_version": 1, **legacy, **({"direction_profile": profile} if profile else {}),
            **({"assembly_style": assembly_style} if assembly_style else {}),
            **({"visual_theme":theme} if theme else {}),
            **({"pacing_style":pacing} if pacing else {}),
            **({"quality_profile":recovery} if recovery else {}),
            **({"production_profile":plan["production_profile"]} if plan.get("production_profile") else {})}

