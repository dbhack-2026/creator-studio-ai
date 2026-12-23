"""Scene-local, bounded camera direction for admitted contextual stills.

No inferred subject movement, arbitrary scene-index cycling or cross-clip
dependency. A tight-crop check uses the existing subject and narration gate.
"""
import re

ZOOM = 1.06
# Slight extra crop margin covers the encoder's integer pixel rounding.
GATE_ZOOM = 1.07
CAMERAS = ("fixed", "push", "pull")
_DETAIL = re.compile(r"\b(?:close[- ]up|in detail|a closer look|fine details?|macro view)\b", re.I)
_CONTEXT = re.compile(r"\b(?:wide view|wide shot|overview|full view|wider view|in context)\b", re.I)
_UNCERTAIN = re.compile(r"\b(?:not|no|never|without|cannot|can't|don’t|don't)\b", re.I)


def requested_camera(scene, seconds, annotated):
    if annotated:
        return "fixed", "annotation_stability"
    if seconds < 2.0:
        return "fixed", "short_narration"
    text = " ".join(str(scene.get(k, "")) for k in ("narration", "setting"))
    detail, context = bool(_DETAIL.search(text)), bool(_CONTEXT.search(text))
    if (detail and context) or ((detail or context) and _UNCERTAIN.search(text)):
        return "fixed", "ambiguous_framing"
    if detail:
        return "push", "explicit_detail"
    if context:
        return "pull", "explicit_context"
    # A still that substitutes for moving footage is context, not action.
    return "pull", "contextual_still"


def camera_evidence(requested, reason, tight_crop=None):
    mode = requested
    if requested != "fixed" and (tight_crop or {}).get("accepted") is not True:
        mode, reason = "fixed", "tight_crop_not_accepted"
    start, end = {"fixed": (1., 1.), "push": (1., ZOOM), "pull": (ZOOM, 1.)}[mode]
    return {"requested": requested, "mode": mode, "reason": reason,
            "zoom_start": start, "zoom_end": end, "tight_crop_evidence": tight_crop,
            "subject_motion_verified": False}
