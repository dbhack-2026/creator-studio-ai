"""Bounded, topic-independent editorial diagnostics; not semantic certification."""
from collections import Counter
import re

def tokens(value):
    return set(re.findall(r"[^\W_]+", value.casefold())) - {"a","an","the","of","in","on","and","with","for","to"}

def review_shots(shots):
    """Review declared shot subjects and identities, never infer pixel content."""
    findings = []
    seen = Counter()
    for i, shot in enumerate(shots):
        expected = tokens(shot.get("query") or "")
        observed = tokens(shot.get("asset_subject") or "")
        identity = shot.get("asset_identity")
        if identity:
            seen[identity] += 1
            if seen[identity] > 1:
                findings.append({"scene_index": i, "code": "repeated_asset"})
        if expected and not observed:
            findings.append({"scene_index": i, "code": "subject_unverified"})
        elif expected and not expected <= observed:
            findings.append({"scene_index": i, "code": "subject_metadata_mismatch"})
    # Composition metadata is optional; absence is not evidence of variety.
    compositions = [shot.get("composition_id") for shot in shots]
    declared = sum(bool(c) for c in compositions)
    for i in range(1, len(compositions)):
        if compositions[i] and compositions[i] == compositions[i-1]:
            findings.append({"scene_index": i, "code": "adjacent_composition_repeat"})
    unique = len({c for c in compositions if c})
    external = [s for s in shots if s.get("kind") in ("licensed_photo", "stock_footage")]
    verified = sum((s.get("semantic_evidence") or {}).get("accepted") is True for s in external)
    return {"verified_external_shots": verified, "external_shots": len(external),
            "verified_external_coverage": verified / len(shots) if shots else 0.0,
            "method": "metadata_only", "findings": findings,
            "composition_coverage": declared / len(shots) if shots else 0.0,
            "composition_diversity": unique / declared if declared else None,
            "requires_human_review": True, "semantic_verified": False}
