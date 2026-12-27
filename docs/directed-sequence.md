# Directed sequences v1

The local creative handoff is content-neutral: ChatGPT or an operator authors a shared visual style and ordered shot intentions, supplies original assets, and binds each shot to a motion contract. It does not call a paid API or claim to generate assets by itself.

1. Call MCP `prepare_directed_sequence(direction)` with version 1, title, format (vertical/landscape), style, and 1–12 scenes. Each scene has scene_id, narration, subject, action, setting, intent (establish/process/detail/payoff), visual_beat, motion_intent, seconds (1.5–12 estimated).
2. Review asset requests, generate original visual material using an available authorized workflow, and stage images through the existing local handoff. Stage any narration WAV under the dedicated narration root.
3. Bind each ID to a distinct hash-pinned primary image and validated layered motion, optionally a narration asset. Call `create_directed_sequence(direction, bindings)` to compile the existing scene plan.
4. Render and review clips through existing production tools, then assemble. Narration determines actual clip duration; shot seconds are planning estimates, not enforced timing. A layered shot is limited to 1.5–12 seconds.
5. In layered motion use `single_shot: true`, `detail_source: null`, `flow: null`, and no detail environmental regions to keep a continuous shot. A scene without moving actors requires nonempty environmental motion, timed state tracks, or legacy flow; camera motion alone is not sufficient. Single-shot receipts report no internal cut.

This workflow is local-only; it preserves per-clip identity and the existing preview-versus-approval gate. The source image and motion masks need editorial review; image animation is not native generative video or a physical simulation. Distinct hashes don't prove semantic diversity. No automatic asset generation, publishing, or main-branch promotion is implied.

## Timed action states

For a visible state change, stage a reviewed initial plate as the primary image and one or more matched end-state originals. On a single shot, add `state_tracks` (1–4 tracks, in back-to-front order). Each requires a content-addressed non-animated `source` target, a bounded convex `polygon`, normalized `start` and `end` (0–1, at least 4% of shot duration), and `reveal` (up/down/left/right/fade). Optional `texture` has kind, direction, speed and strength; this uses the existing bounded environment effect within the track polygon. Use separate regions and schedules to express sequences of actions, not a full-image crossfade. Target aspect ratio must match and the region must have a measurable pixel difference. Sources are hash-verified before encoding. Receipts record target hashes, timing, direction and texture. State changes are not physical simulation, articulated character motion or automatic image registration: review the masks, intermediate frames and final clip before approval.

## Articulated action rigs

A continuous `layered_scene` can also use `articulated_rig`: a parent-first array of 1–8 parts extracted from the existing hash-pinned `source`. Each part has `id`, `parent` (null for the root, otherwise a previously listed ID), `polygon`, `pivot` (normalized rest-space joint point) and `angles` (2–8 keyframes of `at` and relative clockwise `degrees`, starting at rest and spanning the normalized shot). Use a matched clean primary plate without the moving parts. Parent rotations move child pivot locations and orientations; a child with zero relative rotation still follows its parent. Parts render back to front in declared order; state tracks render behind the rig and independent actors in front. No tracked segmentation, inverse kinematics, collision simulation or occlusion reconstruction is claimed. The author must review the clean plate, masks and joint contact.

### Smooth articulated timing

New rigs normalize to `rig_timing: "smooth_c2"`: native 30 fps (no 24-to-30 duplicate cadence), bounded quintic Hermite interpolation with shared velocity and zero acceleration at authored waypoints, no angular overshoot on a monotone segment, and intentional pauses and reversals retained. `rig_timing: "legacy"` preserves the previous 24 fps segment-by-segment cubic easing for comparison. The normalized timing participates in the clip input fingerprint. To hold a payload or wrist upright while its pivot follows a parent, mark that child `orientation: "world_fixed"` with all-zero angle keys. Parts without this option retain relative orientation. This is authored 2D kinematics, not a collision-aware physical simulation.

## Action-anchored sound

Optionally bind `sound_cues` (1–4 per scene) alongside the visual and narration assets. Stage original sound effects as PCM16 mono/stereo WAV files (16–48 kHz, 0.1–30 seconds, at most 6 MiB) under the local `CREATOR_SOUND_ROOT`. Each cue has `asset: {file, sha256, origin}` (origin `chatgpt_generated` or `operator_original`), `start`, `end`, and `peak_db` (-36 to -12 dBFS). The original sound source must be a regular, non-symlink, hash-matching file. No remote or paid provider is invoked.

An anchor is one of:
- `{"kind":"fraction","at":0.2}` (fraction of the measured narration clock);
- `{"kind":"state_track","index":0,"edge":"start"}` (actual measured start/end of the specified state track);
- `{"kind":"joint_key","part":"arm","key":1}` (actual keyframe timing on the rendered native rig clock).

Use distinct start/end anchors at least 2% of the scene apart. The mixer trims longer effects, never stretches or loops shorter ones, applies edge fades, ducks the effects under speech, and limits the combined signal. It outputs an exact 48 kHz mono sample count without changing the narration, captions or clip duration. Each render receipt records source hash and resolved sample intervals, gain, and ducking. Sound bindings participate in clip identity; changing a sound cue invalidates that clip's approval. Invalid or missing assets/anchors fail closed. The cloud handoff does not accept local sound files. This is deterministic sound placement, not sound generation or an editorial audio review; listen to the result before approval.

## Frame-locked cinematic assembly

New directed sequences select `assembly_style: "frame_locked_v1"` for local review previews. Existing scene plans can opt in explicitly; changing only this assembly setting does not invalidate selected clip versions. Other production profiles and chapter-dip previews retain their current behavior.

The assembly rebuilds one continuous 30 fps picture clock from the reviewed clips, and one 48 kHz PCM narration/sound-effects clock (1,600 samples per frame), then encodes AAC once. Source AAC packet/encoder padding no longer accumulates at joins. A source whose first picture starts slightly after audio is reconciled by a bounded leading still frame (up to three frames); if audio starts later, bounded silence preserves its original timing. Larger start offsets and discrepancies over 100 ms fail closed. Only quiet surplus tail audio may be trimmed; audible overflow fails rather than cutting off speech. Five-millisecond edge ramps suppress clicks, not narrative overlap. The final output has measured frame count, video packet timestamps, and exact stream durations; the output receipt records per-clip adjustments and audio loudness/peak. Final mastering, if required, is followed by exact sample trimming and re-verification. Caption offsets use the reconciled frame budget and baked captions stay in the selected picture.

This is a timing/technical continuity improvement, not automatic creative transitions or color grading. It re-encodes picture once, preserves original shot order and action timing (within a frame if source start rounding is necessary), and requires editorial review. Separate post-assembly original scores and approved final exports are not supported with this preview-only style yet. Use the existing hard-cut approval path for approved deliverables.

## Seam-aware motion compositing

Layered motion and standalone directional flow normalize to `edge_blend: "inward_feather_v1"` (part of the clip input identity). The new default uses a scale-aware, inward smoothstep matte: stationary-region boundary pixels and pixels outside the authored polygon are unchanged; motion gradually increases toward its interior. Narrow regions retain their central detail. Actor and articulated-part silhouettes use a much finer feather rather than the broad environmental ramp. This is applied to environmental texture, flow, and matched-state reveals. Use `edge_blend: "legacy"` only for controlled comparison with the prior blend.

Masks still need to follow the actual material boundary and exclude static geometry such as a pool rim or hand. This does not automatically segment the foreground, reconstruct occluded pixels, register unmatched source images, or simulate fluid interactions. Review intermediate decoded frames near the seam as well as the motion interior before approval; a mathematical matte check is not proof that the generated images match.

## Static foreground occlusion

A layered shot may add `foreground: {"wide": [{"id":"rail","polygon":[[...],...]}], "detail":[]}`. These are operator-reviewed opaque contours in the original clean plate's coordinates (not a bounding rectangle around a transparent object). Each shot accepts up to eight simple, possibly concave 3–24-vertex polygons, with bounded individual and total area; single shots may only use the wide contours. The binding changes clip identity, so a previously approved version cannot silently be reused with changed depth ordering.

The renderer restores the original foreground over environmental effects, state changes, articulated parts and independent actors before applying the camera transform. A supersampled coverage matte keeps thin contours sharp and the opaque core exact. Sampled composed-frame receipts report the number of foreground core pixels changed by underlying moving layers before restoration and after restoration; a declared polygon without actual overlap does not count as observed occlusion. All declared foreground contours are in front of **all** motion. This is explicit 2-D occlusion, not automated semantic segmentation, depth prediction, transparency reconstruction, or a moving occluder. Review glass rims and other transparent materials carefully; protect only visible opaque/highlight contours, not the glass interior. New bindings must be reviewed before approval.

Protected foreground is also excluded from the environmental texture source and from a bounded neighborhood of the refractive warp. This is important because restoring the visible rail alone would still allow the renderer to drag its sampled colors into adjacent water. The motion guard tapers near the foreground rather than fabricating hidden material. Static state reveals can still overlap protected contours internally; restoration is applied after the reveal. The receipt distinguishes foreground restoration from actual texture-guard use.

## Image-guided foreground boundary refinement

An opaque foreground contour may optionally specify `"refine":{"method":"seeded_color_v1","radius":0.006}`. The radius is a fraction of the shorter plate edge (0.002–0.018, capped at 12 source pixels). The reviewed/coarse polygon supplies definite eroded foreground and expanded background seeds. Local normalized color statistics classify only the narrow uncertain band and regularize the contour; definite seeds remain unchanged. The candidate must improve measured image-edge support, retain a bounded area and perimeter, and stay inside the change budget. Low-contrast, very thin, oversized, jagged or excessive-change cases retain the supplied contour unchanged. The receipt records requested/effective search radius, proposed/accepted changes, edge contrast, and fallback reason.

This is assisted segmentation for an **already identified opaque foreground region**, not fully automated object detection, semantic segmentation, depth inference, or transparent-material matting. Confidence metrics are technical proxies only; strong specular/internal edges may still mislead the classifier. Keep reviewed boundaries for transparent/highly reflective objects and inspect new candidate previews before approval. Explicitly enabling or changing refinement changes clip identity. No model/download/service or additional runtime dependency is introduced.

### Image-bound semantic region handoff (v1)

For a still primary asset, `prepare_semantic_scene(asset, scene_id, intent)` returns
a bounded JPEG preview, source SHA-256, and a coordinate/role brief for the vision
director. Coordinates are normalized against the entire upright original, not
the cropped output. The director inspects that image and returns a version-1
report with the same scene ID and digest, an attested origin
(`chatgpt_vision` or `operator_reviewed`), and labeled regions.

- `moving_material`: convex polygon and explicit environment effect (kind,
  direction, speed, strength).
- `opaque_foreground`: simple polygon, optionally with seeded boundary refinement.
- `transparent_material`, `static_background`, `uncertain`: annotation boxes
  only; never directly become a motion layer or occluder.

Pass the report as `semantic_map` next to the still `visual_asset` in the
directed-sequence binding, or call `bind_semantic_scene` directly. The compiler
checks scene and primary image identity, reads the hash-verified image, creates
a continuous layered shot, and rejects any later mismatch between the map and
rendered layers. Reports participate in clip identity and render receipts.
Existing hand-authored actor, rig and state-track contracts remain supported;
semantic binding does not overwrite those contracts.

This is a bounded director-assisted handoff, not built-in neural segmentation,
a depth estimator or a physics simulation. Annotation boxes are descriptive,
not masks; the director must supply actual moving and opaque contours and review
the resulting video. No provider API, local model weight download or paid
inference is invoked. A future detector may supply the same reviewed schema.
