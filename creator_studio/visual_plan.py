"""Topic-independent shot intent, provider capabilities and selection evidence.

This layer controls discovery, not factual research or semantic certification.
Provider callbacks are lazy; the production resource policy remains in the engine.
"""
from dataclasses import dataclass
import re

DIRECTIONS = ("establishing", "detail", "action", "context")
STOP = {"is", "are", "was", "were", "can", "could", "would", "should", "will",
        "must", "this", "that", "these", "those", "it", "they", "their", "our",
        "your", "you", "we", "what", "when", "how", "why", "which", "if", "not",
        "more", "most", "already", "first", "then", "about", "into", "from"}


@dataclass(frozen=True)
class Capability:
    name: str
    kind: str
    discover: object


def discovery_queries(subject, narration):
    """Primary authored subject plus one bounded narration-derived variant.

    Never replace the subject with generic visual terms. Enrichment is search
    only: the original subject and narration remain the acceptance targets.
    """
    subject = " ".join(subject.split())
    if not subject:
        return []
    base = list(dict.fromkeys(re.findall(r"[^\W_]+", subject.casefold())))
    words = [w for w in re.findall(r"[^\W_]+", narration.casefold())
             if len(w) > 3 and w not in STOP and w not in base and w not in {"a", "an", "the", "of", "in", "on", "and", "with", "for", "to"}]
    extras = list(dict.fromkeys(words))[:2]
    alt = " ".join([subject, *extras])
    return [subject] + ([alt] if extras and len(alt) <= 120 else [])



def contextual_rank(items, subject, narration):
    """Rank metadata before downloads; pixel acceptance remains independent."""
    def words(value):
        return set(re.findall(r"[^\W_]+", str(value).casefold())) - STOP - {
            "a", "an", "the", "of", "in", "on", "and", "with", "for", "to"}
    target = words(subject)
    context = words(narration) - target
    def score(item):
        observed = words(" ".join(str(item.get(k) or "") for k in
                                  ("title", "subject", "description", "tags")))
        return (len(target & observed) / max(1, len(target)),
                len(context & observed) / max(1, len(context)))
    return sorted(items, key=score, reverse=True)

def capabilities(*, subject, narration, orientation, cloud, semantic,
                 enabled, pexels_video, pexels_photo, commons_video, commons_photo,
                 archive_video, openverse_photo, studio, local, license_first=False, studio_motion=None, commons_video_retry=None):
    """Ordered provider registry; cloud keeps its existing Pexels-only policy."""
    queries = discovery_queries(subject, narration)
    if not queries:
        return []
    main = queries[0]
    def entry(name, kind, callback, *args, preserve_order=False):
        # Verified search has already ranked candidates before reservation.
        # Do not reorder its action-aware results by generic context.
        return Capability(name, kind, lambda: callback(*args) if preserve_order else contextual_rank(callback(*args), subject, narration))
    result = [entry("pexels", "video", pexels_video, main, orientation)]
    if cloud:
        return result
    if "commons" in enabled:
        result.append(entry("commons", "video", commons_video, main, preserve_order=commons_video_retry is not None))
        if semantic and commons_video_retry is not None:
            result.append(entry("commons_retry", "video", commons_video_retry, main, preserve_order=True))
    if "archive" in enabled:
        result.append(entry("archive", "video", archive_video, main))
    if studio_motion is not None:
        result.append(entry("studio", "motion", studio_motion, main))
    result.append(entry("pexels", "image", pexels_photo, main, orientation))
    if "openverse" in enabled:
        result.append(entry("openverse", "image", openverse_photo, main))
    if "commons" in enabled:
        result.append(entry("commons", "image", commons_photo, main))
    # At most one contextual search per provider, after the primary attempts.
    # Only extend discovery when actual pixel verification is enabled.
    if semantic and not license_first and "commons" in enabled and len(main) <= 118 and '"' not in main:
        result.append(entry("commons", "image", commons_photo, '"' + main + '"'))
    if semantic and len(queries) > 1:
        extra = queries[1]
        if "commons" in enabled and not license_first:
            result.append(entry("commons", "image", commons_photo, extra))
        if "openverse" in enabled:
            result.append(entry("openverse", "image", openverse_photo, extra))
    if studio is not None:
        result.append(entry("studio", "original", studio, main))
    if local is not None:
        result.append(entry("local", "curated", local, main))
    return result


def selection_evidence(match, *, fallback_style=None):
    """Composition is declared only when authored metadata actually exists."""
    if match is None:
        return {"asset_provider": "original_fallback", "asset_license": "original",
                "composition_id": "placeholder:" + fallback_style,
                "composition_method": "declared_placeholder_style"}
    composition = match.get("composition_id")
    if not isinstance(composition, str) or not composition.strip():
        composition = None
    return {"asset_provider": match.get("provider") or "curated_local",
            "asset_license": match.get("license"), "asset_source": match.get("source"),
            "asset_creator": match.get("photographer"), "asset_license_url": match.get("license_url"),
            "discovery_category": match.get("discovery_category"),
            **({k:match[k] for k in ("asset_sha256","asset_bytes","provider_sha1","acquisition","rights_review","shot_key") if k in match} if match.get("provider")=="web_handoff" or match.get("acquisition")=="commons_exact_reference" else {}),
            "composition_id": composition,
            "composition_method": "declared_asset_metadata" if composition else "unknown"}


