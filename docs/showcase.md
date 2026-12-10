# Loop Lore Reference Showcase

Executable reference for what the engine produces for a Loop Lore short.
Two hand-authored VideoSpecs — the primary topic and a second topic that
demonstrates brand consistency — rendered through the full production
pipeline with complete QA artifacts.

## Topics

| Topic | Scenes | Duration | Families |
| --- | --- | --- | --- |
| Why Your Brain Makes You Overthink Everything | 7 | 29.5 s | cinematic_hook, kinetic_type, concept_diagram, process_flow (feedback loop), comparison, atmospheric_metaphor, quote_insight |
| Why You Forget a Name the Second You Hear It | 6 | 24.0 s | cinematic_hook, concept_diagram, kinetic_type, process_flow, infographic, quote_insight |

Both specs are defined in `engine/showcase/loop_lore.py` and validated by
`tests/unit/test_showcase.py` against the same strict Pydantic contracts the
autonomous director must satisfy: validated scene-family payloads, brand-token
transitions, sequential scene ids, 1080x1920 @ 30 fps, 20-30 s total.

## Running

```bash
python scripts/render_showcase.py                    # both topics, standard profile
python scripts/render_showcase.py --profile fast_preview --only overthinking
```

Output per topic under `data/showcase/<topic>/` (not committed):

- `final.mp4` — the delivery master (H.264 High@4.1, yuv420p 8-bit, +faststart)
- `thumbnail.jpg`, `manifest.json` — pipeline manifest with checksum and probe
- `qa/technical_report.json` — technical QA verdict (blocking gate)
- `qa/sampled_frames/` — one mid-scene frame per scene
- `qa/contact_sheet.jpg` — tiled contact sheet for human review
- `qa/creative_report.json` — creative-review record (see limitations)
- `showcase_summary.json` — families, durations, probe, checksum in one file

## Known environment limitations (honest scope)

- **Creative QA**: `run_creative_review` requires an LLM provider. Without
  `VIKARA_DIRECTOR_PROVIDER` configured, the creative report documents that
  the AI review was skipped and provides frames + contact sheet for human
  review. The vision path itself is covered by tests with provider fakes.
- **Audio**: no narration/music provider configured in the sandbox, so
  showcase renders are silent; narration, mixing, and captions run in the
  normal pipeline when providers are configured.
- **2D only**: the showcase uses the motion-graphics families. Blender scenes
  render with `BLENDER_WORKBENCH` in CPU environments; `CYCLES` needs a GPU.

## Brand consistency

Both topics consume the same versioned brand (`load_brand("loop_lore", "1")`):
identical palette roles, typography, safe areas, motion tokens, and
transition vocabulary. The variant deliberately reuses four of the primary's
families and adds `infographic`, showing the brand holding across different
narrative structures.
