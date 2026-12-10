# Quality assurance

QA has two gates: a deterministic technical gate that must pass, and an
optional AI creative review whose acceptance is decided by a deterministic
scorecard, not by the model.

## Technical QA (blocking)

`engine/qa/technical.py` probes the final MP4 and blocks delivery when
anything is nonconforming: duration tolerance against the timeline, codec,
resolution, fps, and — since the production-encode upgrade — a strict
`pix_fmt == yuv420p` check on the universal-compatibility master
(H.264 High@4.1, 8-bit 4:2:0, +faststart). Failures are permanent job errors,
not warnings.

## Creative QA (optional, scored)

`engine/qa/creative.py` reviews the actual rendered output:

- One mid-scene frame per scene is extracted (`sample_frames`) and a tiled
  **contact sheet** is built with ffmpeg (`build_contact_sheet`) — both are
  kept for human review even when no AI runs.
- When the configured provider supports vision (`VisionProvider` protocol),
  the reviewer receives the frames as base64 images plus the scene plan and
  narration; otherwise it reviews the plan only and the report records
  `frames_reviewed: false`.
- The model returns 9 category scores and tiered findings
  (`critical | hard | major | minor | warning | advisory`).

### Acceptance policy (deterministic)

`compute_scorecard()` applies fixed weights and thresholds:

| Category | Weight |
| --- | --- |
| brand_consistency | 0.15 |
| composition | 0.15 |
| typography_readability | 0.10 |
| motion_quality | 0.10 |
| storytelling_relevance | 0.15 |
| scene_variety | 0.10 |
| audio_quality | 0.10 |
| caption_quality | 0.05 |
| technical_integrity | 0.10 |

Accepted iff: **no blocking findings AND overall ≥ 85 AND every category
≥ 80.** Missing categories default to 80 — they meet the category threshold
but drag the weighted overall down. The scorecard, weights, thresholds,
contact-sheet path, and sampled-frame paths are stored in
`creative_report.json`.

## Artifacts

Per job under `data/jobs/<job>/qa/`:

- `technical_report.json` — probe results and pass/fail with reasons
- `creative_report.json` — review, scorecard, frames flag, artifact paths
- `contact_sheet.jpg`, `sampled_frames/` — human-review evidence
- `revisions.json` — the full repair audit trail (see `docs/revision.md`)

Without an AI provider configured (`VIKARA_QA_CREATIVE_REVIEW=false` or no
provider), creative QA is skipped and only technical QA gates delivery — the
showcase renders in `docs/showcase.md` work exactly this way.
