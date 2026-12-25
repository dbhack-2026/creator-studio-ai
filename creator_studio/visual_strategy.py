"""Conservative, topic-independent routing for explicitly adaptive scenes."""

from .direction_profile import INTEGRATED

GOALS = ("show_action", "explain_process", "compare")


def explainer_preference(scene, profile=None):
    """A declared explanatory mechanism wins over generic stock in this profile."""
    if profile != INTEGRATED or scene.get("media_strategy") != "adaptive":
        return None
    from .causal_direction import plan
    if plan(scene, profile) is not None:
        return "conditional_explanation_preferred"
    from .component_direction import plan as component_plan
    if component_plan(scene, profile) is not None:
        return "component_breakdown_preferred"
    if (scene.get("graphic") or {}).get("motion"):
        return "authored_mechanism_preferred"
    return None


def route(scene, *, stock_enabled, verifier_available, profile=None):
    """Choose only capabilities that the existing renderer really supports.

    One shot is insufficient evidence for a two-sided comparison. Prefer a
    spoken-label comparison graphic. Other goals permit verified photographic
    media; a user-authored standalone graphic is the explicit alternative.
    """
    goal = scene["visual_goal"]
    if goal == "compare":
        return "original_graphic", "comparison_layout_preferred"
    if (preference:=explainer_preference(scene, profile)):
        return "original_graphic", preference
    if not stock_enabled:
        return "original_graphic", "stock_not_enabled"
    if not verifier_available:
        return "original_graphic", "semantic_model_unavailable"
    return ("stock" if goal == "show_action" else "hybrid"), "try_verified_media"


def evidence(goal, selected, reason, attempts, photo_attempts=0):
    return {
        "visual_goal": goal, "selected_strategy": selected,
        "strategy_reason": reason, "stock_candidates_considered": attempts,
        "photo_candidates_considered": photo_attempts,
        "allowed_alternative": selected in ("original_graphic", "photo_context", "photo_explainer") and goal != "compare",
        "editorial_quality_verified": False,
    }

