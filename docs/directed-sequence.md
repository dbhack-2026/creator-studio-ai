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
