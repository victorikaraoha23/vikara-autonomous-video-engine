# Observability

`engine/observability/metrics.py` is a lightweight, thread-safe in-process
registry. Every observation also emits a structured log event, so the
pipeline is watchable from logs alone or scrapable at one endpoint.

## What is tracked

- **Stage durations** — direct, assets, audio, render, qa; success and error
  counts separately (`stage_timer`).
- **LLM calls** — per provider / model / purpose / outcome, with duration and
  token totals. Purposes: `storyboard`, `revision`, `scene_repair`,
  `creative_review`, or `unattributed`.
- **Scene renders** — duration per renderer label
  (`remotion-<version>`, `blender`, `checkpoint`).
- **QA outcomes** — accepted / revised / human_review counts plus overall
  score p50/p95.

## Reading it

```
GET /v1/metrics        # requires X-API-Key when configured
```

Returns counters, per-key duration summaries (count / total / avg / max /
last), LLM token totals, and QA outcome aggregation with score percentiles.
The registry is per-process; for multi-worker deployments scrape each worker
or ship the structured log events.

## Structured logs

All observations log at INFO with `metric` / `stage` / `purpose` style keys
in the `extra` payload. Set `VIKARA_LOG_JSON=true` (default) for JSON lines.

## Render profiles

`VIKARA_RENDER_PROFILE` (or per-request `render_profile`) selects how
Remotion renders intermediate scene clips:

| Profile | CRF | Scale | Use |
| --- | --- | --- | --- |
| `fast_preview` | 26 | 0.5 | quick iteration |
| `standard` (default) | 16 | 1.0 | production |
| `high` | 12 | 1.0 | maximum intermediate quality |

Delivery encoding is unaffected: every profile still produces the
normalised, universally compatible H.264 master.

## Remotion bundle reuse

The Remotion project is bundled once per source-state content digest and
reused across all scene renders (`VIKARA_RENDER_BUNDLE_CACHE=true`, the
default), instead of re-running webpack per scene. Stale bundles are pruned;
bundle or render failures automatically fall back to entry-point rendering.
