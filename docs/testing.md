# Testing strategy

The suite protects two invariants above all: **model output never reaches a
renderer unvalidated**, and **stored VideoSpecs keep validating across
upgrades**. Everything else supports those.

## Layers

| Layer | Location | Runs in CI | Purpose |
| --- | --- | --- | --- |
| Unit | `tests/unit/` | yes | contracts, validators, scoring policy, triage, prompts, metrics, profiles — no rendering |
| Integration | `tests/integration/` | yes | real renders: full pipeline, worker lifecycle, revision ladder, callbacks, API |
| Blender-gated | both | auto-skip | skipped when no Blender binary (`blender_available()` gate) |

Real-render integration tests run in CI (ffmpeg, Blender, headless Chromium
installed there) and locally whenever `remotion/node_modules` and a browser
are present; they skip cleanly otherwise.

On restricted machines that lack system NSS/NSPR libraries or a fontconfig
tree, Remotion's headless browser and the caption burn-in still work when
`VIKARA_RENDERER_LIB_PATH` points at locally extracted Chromium runtime
libraries and `VIKARA_FONTCONFIG_PATH` points at a minimal fontconfig
directory; see [pilot](pilot.md) for the exact recipe.

## Running

```bash
python -m pytest -ra
ruff check --select F821 api engine workers blender/scripts tests
cd remotion && npx tsc --noEmit && npx remotion compositions src/index.ts
```

## Test doubles

- `tests/helpers.py` — `FakeProvider` (scripted `TextProvider` recording every
  call) and `valid_plan` (a valid two-scene plan fixture).
- Vision path: fakes subclass `FakeProvider` adding `complete_with_images`,
  matching the `VisionProvider` runtime-checkable protocol — no network, no
  API keys.
- Rendering is never mocked inside the pipeline: integration tests either
  render for real or are skipped.

## What each module's tests pin down

- `test_scene_spec`, `test_scene_families` — every family validator, graph
  rules, uniqueness/duration caps, backwards compatibility of stored specs.
- `test_brand_tokens` — registry, semantic palette, safe-area math, export
  drift between Python tokens and the checked-in Remotion JSON.
- `test_storyboard`, `test_director_creative` — plan parsing, repair
  re-prompting, understanding/narrative contracts, consecutive-family rule,
  prompt contracts.
- `test_revision_system` — triage table, escalation ladder, scene-swap
  isolation, id forcing, invalid-payload retention, per-attempt cap, audit
  log round-trip.
- `test_qa_upgrade`, `test_creative_qa` — scorecard policy (thresholds,
  blocking severities, missing-category defaults), vision vs text-only
  review, contact-sheet tiling/padding.
- `test_worker` / `test_qa_worker` — real pipeline through the worker: stage
  records, scene repair vs full replan vs budget exhaustion with real
  renders, human-review flagging.
- `test_observability` — registry aggregation, timers, purpose attribution.
- `test_render_profiles` — profile mapping, render flags, bundle command
  shape, entry-point fallback, source-digest sensitivity.
- `test_showcase` — the reference specs validate and satisfy the showcase
  band (≥6 families, 20-30 s, brand transitions).

## Conventions

- No test depends on network or real API keys; providers are faked at the
  `TextProvider` / `VisionProvider` protocols.
- Determinism matters: seeded randomness lives in Remotion components only;
  scoring and triage are pure functions.
- Long-render tests use real ffmpeg/Remotion but small dimensions (320x568)
  to stay fast; the showcase proves full-resolution output separately.
