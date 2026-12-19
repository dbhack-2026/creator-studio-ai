# Adaptive visual strategy v1

A Scene Plan v1 scene may explicitly opt into `media_strategy: "adaptive"` with one of three visual goals. The scene still requires a validated standalone graphic with distinct narration-grounded labels. No topic-specific branches, arbitrary URLs, or paid generation calls are introduced.

| Goal | Preferred visual | Explicit alternative |
|---|---|---|
| show_action | Semantically admitted moving footage | Authored standalone graphic |
| explain_process | Moving footage with timed annotations | Authored sequence graphic |
| compare | Authored comparison graphic | Same, no discovery necessary |

For example:

```json
{
  "scene_id": "explain",
  "subject": "dough",
  "action": "ferments",
  "setting": "kitchen",
  "narration": "Mix flour and let dough rise.",
  "media_strategy": "adaptive",
  "visual_goal": "explain_process",
  "graphic": {"layout": "sequence", "labels": ["Mix flour", "dough rise"]}
}
```

Add that scene to an existing Scene Plan v1. Set project-level `stock: true` only to authorize stock retrieval. The existing local semantic model must be configured to attempt adaptive stock. Without stock opt-in or the model, or when neither moving footage nor a still passes admission, the renderer uses the authored alternative without inventing a different subject. Existing rights/provider gates are unchanged, and adaptive moving footage additionally requires sampled subject and narration admission. Adaptive footage still excludes unverified studio assets. At most six moving candidates and three still candidates are considered per adaptive scene; existing motion selection and storage limits remain.

Hybrid overlays are drawn using the existing timed narration-grounded annotations. If the complete expected set cannot be produced, the renderer instead creates the authored standalone graphic, dropping credit and identity for the unused asset. No strict stock request is silently converted; existing `stock` and `original_graphic` behavior is unchanged.

The output evidence records the requested visual goal, selected strategy, reason and candidate count. For adaptive scenes, fulfillment means the explicit allowed strategy was rendered, not that the intended action was semantically established by the graphic. The quality evaluator flags an adaptive alternative for editorial review. Semantic admission is a sampled model heuristic, not a guarantee of relevance or artistic quality. Approval remains explicit. Clip fingerprints stay bound to the unchanged plan and stock opt-in, so adaptive routing can choose a different supported strategy without requiring a new scene ID.

Tests use actual local FFmpeg encodes, a synthetic moving fixture and stubbed semantic admission for verified-path branching. No test claims to establish real-world footage relevance or professional quality. Future work: stronger dynamic animation and illustration capabilities, automatic visual-goal planning, perceptual ranking and actual semantic model integration tests.

## Native animated fallback (clip contract 2)

Adaptive scenes now render either kinetic narration phrases, an ordered
sequence (only when there is an explicit internal ordering cue), or a
two-part comparison. This is integrated into the existing FFmpeg scene
renderer, not a separate demo/export route. Strict authored graphics retain
the original layout. Stock admission and annotations are unchanged.
Composition metadata names the actual technique; an animated phrase is
not evidence of depicted subject/action, verified claims or professional
quality. Timing is estimated from spoken word offsets. Temporary frame
sequences are bounded, cleaned up, and encoded to the requested resolution.
Adaptive clip fingerprints change so the old static clips are not silently
reused. Existing approvals remain immutable but belong to the old version.
Manual editorial review remains mandatory.

## Verified still context (stock-enabled adaptive clip contract 3)

If moving footage cannot be admitted, reuse the existing photo discovery,
rights and subject/narration pixel gates. Keep the first admitted still in
reserve until moving-media discovery is exhausted. Independent bounded
budgets prevent rejected moving candidates from starving photo discovery.
Correct EXIF orientation before semantic crop evaluation and reject crops
with either native dimension below 70% of the target. The existing camera
filter animates only the admitted still; this is not subject motion.

A still is reported as `photo_context` (show action) or `photo_explainer`
(process with complete timed annotations). Both require editorial review;
comparisons remain authored and no strict request is changed. Only the
selected asset receives credit/identity. Stock-enabled adaptive fingerprints
are revised; offline and strict clips retain their existing fingerprints.
Synthetic image and video fixtures exercise real encoded output with
stubbed semantic admission; production semantic accuracy is not established.
