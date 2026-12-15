"""Explicit milestone-only model provisioning and real pixel inference."""
import os
import re
from pathlib import Path
from huggingface_hub import snapshot_download, HfApi
from PIL import Image, ImageDraw
from creator_studio.semantic import SemanticVerifier

def main():
    revision = os.environ.get("MODEL_REVISION") or HfApi().model_info("openai/clip-vit-base-patch32", timeout=15).sha
    print("Resolved model revision:", revision)
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Immutable model revision required")
    root = snapshot_download("openai/clip-vit-base-patch32", revision=revision,
                             allow_patterns=["*.json", "*.txt", "*.safetensors"],
                             max_workers=2)
    verifier = SemanticVerifier(root)
    # Original synthetic fixtures: test relative ranking, not publication quality.
    fixtures = [
        ("a red circle on a white background", "a blue square on a white background", "circle", "red"),
        ("a blue square on a white background", "a red circle on a white background", "square", "blue"),
        ("a green triangle on a white background", "a red circle on a white background", "triangle", "green"),
    ]
    for positive, negative, shape, color in fixtures:
        image = Image.new("RGB", (224, 224), "white")
        draw = ImageDraw.Draw(image)
        if shape == "circle":
            draw.ellipse((30,30,194,194), fill=color)
        elif shape == "square":
            draw.rectangle((30,30,194,194), fill=color)
        else:
            draw.polygon([(112,20),(20,194),(204,194)], fill=color)
        good, bad = verifier.score(image, positive), verifier.score(image, negative)
        print(shape, "positive", good, "negative", bad)
        assert good > bad, "Relative semantic ranking failed"

if __name__ == "__main__":
    main()
