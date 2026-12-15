"""Optional offline image/text verification. No implicit model downloads."""
import math
from pathlib import Path

class SemanticVerifier:
    def __init__(self, model_dir):
        from transformers import CLIPModel, CLIPProcessor
        import torch
        root = Path(model_dir).resolve(strict=True)
        if not root.is_dir():
            raise ValueError("Expected local model directory")
        self.model = CLIPModel.from_pretrained(str(root), local_files_only=True, trust_remote_code=False, use_safetensors=True).eval()
        self.processor = CLIPProcessor.from_pretrained(str(root), local_files_only=True, trust_remote_code=False)
        self.torch = torch

    def score(self, image, query):
        inputs = self.processor(text=[query], images=image.convert("RGB"), return_tensors="pt", padding=True)
        with self.torch.inference_mode():
            output = self.model(**inputs)
            a = output.image_embeds
            b = output.text_embeds
            return float(self.torch.nn.functional.cosine_similarity(a, b).item())

def assess_image(image, query, verifier, threshold=0.24):
    """Fail closed when verification is explicitly enabled; scores are not probabilities."""
    if not query.strip():
        return {"accepted": False, "reason": "missing_query"}
    try:
        score = float(verifier.score(image, query))
        if not math.isfinite(score) or not -1 <= score <= 1:
            raise ValueError("Invalid cosine similarity")
        return {"accepted": score >= threshold, "score": score, "threshold": threshold,
                "method": "clip_cosine"}
    except Exception:
        return {"accepted": False, "reason": "verification_failed"}


def requires_pixel_gate(candidate):
    """Original authored illustrations use manifest provenance, not photo scoring."""
    return candidate.get("license") != "original" or candidate.get("provider") in ("commons", "openverse")


def assess_editorial_image(image, query, narration, verifier, threshold=0.24, context_threshold=0.20):
    """Require both visual subject and narration context; never average away a failure."""
    subject = assess_image(image, query, verifier, threshold)
    if not subject["accepted"]:
        return subject
    context = assess_image(image, narration, verifier, context_threshold)
    return {**subject, "accepted": context["accepted"], "context": context,
            "method": "clip_subject_and_narration"}


def assess_editorial_clip(frames, query, narration, verifier):
    """Require every sampled frame to support both subject and narration."""
    evidence = [assess_editorial_image(frame, query, narration, verifier) for frame in frames]
    return {"accepted": len(evidence) == 3 and all(e["accepted"] for e in evidence),
            "method": "three_frame_subject_and_narration", "frames": evidence}
