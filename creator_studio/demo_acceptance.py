"""Shared local/CI acceptance checks; never implies editorial approval."""
def validate_demo(report, export, audio, *, hybrid=True):
    if not 30 <= export["duration"] <= 60 or not audio["passes"]:
        raise ValueError("Duration or audio acceptance failed")
    if report.get("narration_engine") != "kokoro":
        raise ValueError("Neural narration required")
    if report.get("quality_review", {}).get("blockers"):
        raise ValueError("Unresolved visual or narration blockers")
    if hybrid:
        shots = report["visual_sources"]
        studio = sum(s["kind"] == "original_3d" for s in shots)
        photos = sum(s["kind"] in ("licensed_photo", "stock_footage") for s in shots)
        if len(shots) < 10 or studio < 2 or (studio + photos)*5 < len(shots)*3:
            raise ValueError(f"Hybrid visual coverage failed: {studio} studio, {photos} photos/footage, {len(shots)} total")
        if any(s["kind"] == "editorial_illustration" for s in shots):
            raise ValueError("Placeholder scene")
