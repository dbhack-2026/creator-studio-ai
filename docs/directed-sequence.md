# Directed sequences v1

The local creative handoff is content-neutral: ChatGPT or an operator authors a shared visual style and ordered shot intentions, supplies original assets, and binds each shot to a motion contract. It does not call a paid API or claim to generate assets by itself.

1. Call MCP `prepare_directed_sequence(direction)` with version 1, title, format (vertical/landscape), style, and 1–12 scenes. Each scene has scene_id, narration, subject, action, setting, intent (establish/process/detail/payoff), visual_beat, motion_intent, seconds (1.5–12 estimated).
2. Review asset requests, generate original visual material using an available authorized workflow, and stage images through the existing local handoff. Stage any narration WAV under the dedicated narration root.
3. Bind each ID to a distinct hash-pinned primary image and validated layered motion, optionally a narration asset. Call `create_directed_sequence(direction, bindings)` to compile the existing scene plan.
4. Render and review clips through existing production tools, then assemble. Narration determines actual clip duration; shot seconds are planning estimates, not enforced timing. A layered shot is limited to 1.5–12 seconds.
5. In layered motion use `single_shot: true`, `detail_source: null`, `flow: null`, and no detail environmental regions to keep a continuous shot. A scene without moving actors requires nonempty environmental motion or legacy flow; camera motion alone is not sufficient. Single-shot receipts report no internal cut.

This workflow is local-only; it preserves per-clip identity and the existing preview-versus-approval gate. The source image and motion masks need editorial review; image animation is not native generative video or a physical simulation. Distinct hashes don't prove semantic diversity. No automatic asset generation, publishing, or main-branch promotion is implied.
