# Quality assurance

The engine has deterministic technical QA and a strict, deterministic creative
scorecard. The production quality profile requires both.

## Technical QA (blocking)

`engine/qa/technical.py` probes the final MP4 and blocks delivery when
duration, codec, resolution, fps, pixel format, audio presence, or required
caption artifacts do not meet the job's profile. Production jobs require a
validated audio mix and a render manifest confirming that SRT captions were
burned into the delivered MP4.

## Creative QA (production blocking)

`engine/qa/creative.py` samples up to the configured maximum across each
scene's entrance, midpoint, and exit. When the configured provider supports
vision, the reviewer receives the individual rendered frames plus the scene
plan and narration. The contact sheet is retained as a human-review artifact.

A text-only review or plan-only review is not evidence of rendered visual
quality and cannot pass the production scorecard.

### Acceptance policy

The deterministic scorecard requires:

- All eleven category scores, each an integer from 0 to 100.
- Weighted overall score of at least 85.
- Every category score of at least 80.
- No critical, hard, or major findings.
- A vision-capable review of actual rendered frames.

Missing category scores count as zero. Invalid scores, missing frames, and
incomplete reviews fail closed. Audio delivery integrity is scored only from
the audio manifest and technical measurements; the model is explicitly not
asked to pretend it has listened to the soundtrack. The scorecard and evidence
paths are written to `qa/creative_report.json`.

The reviewer receives per-scene visual context alongside the plan: shot intent
and camera movement, the character archetype and action, and the environment
kind and motion mode. `character_consistency` judges whether a recurring
archetype reads as the same person across scenes (silhouette, proportions,
color treatment); `environment_continuity` judges whether recurring spaces
keep their identity. Absence of characters or recurring environments is not
penalized — those categories are judged from what the frames actually show.

| Category | Weight |
| --- | ---: |
| brand_consistency | 0.10 |
| composition | 0.10 |
| typography_readability | 0.10 |
| motion_quality | 0.10 |
| storytelling_relevance | 0.15 |
| scene_variety | 0.10 |
| character_consistency | 0.05 |
| environment_continuity | 0.05 |
| audio_delivery_integrity | 0.10 |
| caption_quality | 0.05 |
| technical_integrity | 0.10 |

See [production quality profiles](production-readiness.md) for required
configuration and acceptance behavior.

## Artifacts

Per job under `data/jobs/<job>/qa/`:

- `technical_report.json` — probe results and pass/fail reasons
- `creative_report.json` — review, scorecard, frame-review flag, and artifact paths
- `contact_sheet.jpg`, `sampled_frames/` — human-review evidence
- `revisions.json` — bounded scene-repair audit trail
