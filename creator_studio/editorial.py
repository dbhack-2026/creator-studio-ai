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
    return {"method": "metadata_only", "findings": findings,
            "requires_human_review": True, "semantic_verified": False}
