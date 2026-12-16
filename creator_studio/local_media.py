"""Operator-curated, keyless local footage with explicit license metadata."""
import json
import re
from pathlib import Path

LICENSES = {"CC0", "CC-BY-4.0", "original"}

def local_candidates(root: Path, query: str) -> list[dict]:
    root = root.resolve()
    manifest = root / "manifest.json"
    if not manifest.is_file():
        return []
    words = set(re.findall(r"[a-z0-9]+", query.lower()))
    if not words:
        return []
    ranked = []
    for item in json.loads(manifest.read_text(encoding="utf-8")):
        # Only the renderer may attach decoded motion evidence.
        item = {k: v for k, v in item.items() if k != "_preflight_motion"}
        if item.get("license") not in LICENSES or not item.get("source") or not item.get("photographer"):
            continue
        path = (root / item["file"]).resolve()
        if not path.is_relative_to(root) or path.suffix.lower() not in {".mp4", ".jpg", ".jpeg", ".png"} or not path.is_file():
            continue
        if item.get("visual_type") == "studio_3d" and (item["license"] != "original" or path.suffix.lower() not in {".png", ".mp4"}):
            continue
        tags = set(re.findall(r"[a-z0-9]+", str(item.get("tags", "")).lower()))
        score = len(words & tags)
        # Authored visuals bypass pixel verification, so a one-keyword
        # overlap must never silently substitute a different subject.
        if score and (item["license"] != "original" or words <= tags):
            subject = item.get("subject") or item.get("tags") or ""
            if isinstance(subject, list):
                subject = " ".join(str(tag) for tag in subject)
            ranked.append((score, {**item, "subject": subject if isinstance(subject, str) else "", "url": str(path), "kind": "video" if path.suffix.lower() == ".mp4" else "image"}))
    return [item for _, item in sorted(ranked, key=lambda pair: -pair[0])]
