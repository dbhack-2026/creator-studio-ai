# Dynamic scene plan v1

This is a renderer input contract, not an automatic script writer or a claim of professional quality. Existing storyboard inputs still work. Any client can author a plan; no topic-specific code or custom asset is required.

```json
{
  "schema_version": 1,
  "title": "Bread making",
  "format": "vertical",
  "tts": "espeak",
  "stock": false,
  "scenes": [
    {
      "scene_id": "prepare",
      "narration": "Mix flour and let dough rise.",
      "subject": "dough",
      "action": "ferments",
      "setting": "kitchen",
      "media_strategy": "original_graphic",
      "graphic": {"layout": "sequence", "labels": ["Mix flour", "dough rise"]}
    }
  ]
}
```

Use the existing CLI: `python -m creator_studio.cli plan.json --output out --resolution 360`.
Use `create_video_from_plan` with the local MCP server, or POST the plan to
`/jobs/scene-plan` with the local dashboard API. Cloud APIs are unchanged.

Supported strategies:
- `original_graphic` requires an existing supported standalone sequence/comparison layout with distinct labels present in the narration.
- `stock` requires project-level explicit `stock: true`. Subject, action and setting form the actual stock query. The existing rights-aware provider selection and fallback are unchanged. A title-card fallback does not satisfy the stock request.

Scene IDs are unique within the plan and stable through validation and encoding. Result evidence reports requested fields, actual media kind, measured duration and start time, segment name and media request fulfillment. This is a media-kind check, not proof of visual semantic accuracy. No claims are automatically verified. Timing is based on actual generated narration; no unimplemented camera or timing directives are accepted.

Local segment files may be used for review; cloud cleanup may remove intermediates. Individual clip regeneration, richer visual generation, automatic topic research and autonomous script writing are future platform work.
