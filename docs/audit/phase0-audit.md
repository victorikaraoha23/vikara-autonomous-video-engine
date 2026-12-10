# Phase Zero — Repository Audit

**Commit audited:** `3703187` (main, post PR #11) · **Date:** 2026-12-10
**Scope:** full inspection of API, schemas, database, director, storyboard, timeline, assets, rendering (Remotion/Blender/FFmpeg), audio, captions, QA, orchestration, delivery, tests, CI, Docker, and documentation.
**Verification run during audit:** `pytest tests/` → 220 passed, 0 failures, 8 skipped (Blender-gated paths covered in CI, which installs Blender). CI workflow verified: ruff F821, pytest, `tsc --noEmit`, `remotion compositions`, migration check, both Docker image builds.

## What already exists and is correct (do not rewrite)

- **Orchestration** (`engine/orchestration/worker.py`): atomic job claims, heartbeats, stale-job recovery, bounded retries with backoff, cooperative cancellation, scene-level DB checkpoints reused across retries, webhook dispatcher thread. Matches directive Phase 12 requirements.
- **Safety of AI output**: every model response passes through strict Pydantic validation (`engine/director/storyboard.py`); no generated code, shell, or JS can reach the renderers; director failures are permanent (no futile retries).
- **Security**: per-endpoint API-key auth, job-scoped signed download URLs, HMAC-signed webhook callbacks with host allowlist, SSRF private-network denial, production config fails closed (`engine/config.py::enforce_production_security`), subprocess calls use argument arrays everywhere.
- **Technical QA** (`engine/qa/technical.py`): blocking checks for codec, container, duration, dimensions, fps, audio presence, black frames, frozen sections, and `pix_fmt == yuv420p`.
- **Deterministic timeline** (`engine/animation/timeline.py`), scene checkpoints keyed by input hash, manifest + checksum per render.
- **CI/CD hygiene**: two Docker images, Alembic as schema authority, no secrets in repo, `.env.example` documented.

## Findings

Severity: **Critical** blocks production quality · **High** materially affects reliability/quality · **Medium** should be improved · **Low** optional.

### Critical

| # | Finding | Evidence |
|---|---------|----------|
| C1 | **Creative QA does not review rendered frames.** Module docstring advertises "AI review of sampled frames", but `run_creative_review()` receives only the scene plan + narration; `sample_frames()` artifacts are never sent to any vision-capable reviewer. The reviewer judges intent, not output. | `engine/qa/creative.py` |
| C2 | **One effective scene family.** The only real 2D family is `remotion_typography` (title/subtitle card with 3 animations). No concept diagrams, process flows, comparisons, quotes/insights, infographics, or atmospheric metaphors. Directive Phase 3 families 2–8, 10 do not exist. | `engine/animation/scene_spec.py`, `remotion/src/SceneClip.tsx` |
| C3 | **No brand system.** Colors (`#df1377`, `#4169e1`, `#101014`) are hard-coded in TSX and Blender defaults; typography is system Arial; no bundled fonts (rendering depends on host fonts, violating the directive's "no internet font fetching" requirement); no design tokens; no Loop Lore identity. | `remotion/src/SceneClip.tsx:22-24`, `engine/animation/scene_spec.py` |
| C4 | **Director produces the exact "slideshow" the directive forbids.** The script path maps sentences to title cards verbatim ("use its sentences … as the on-screen title text"). No content understanding, narrative arc, visual storytelling, or scene-family selection. | `engine/director/prompts.py:script_plan_prompt` |

### High

| # | Finding | Evidence |
|---|---------|----------|
| H1 | **Hard cuts only.** Scenes are individually normalised then concat-copied; there is no transition language at all (no wipes, masks, scale or light transitions). | `engine/rendering/pipeline.py`, `engine/rendering/ffmpeg.py::concat_clips` |
| H2 | **Captions are sidecar-only and word-estimated.** SRT/VTT are generated from word-count timing and delivered via API; captions are never rendered into the video, and there is no caption-safe-area concept. | `engine/audio/captions.py`, `api/app/routes/jobs.py` |
| H3 | **Creative QA has no scoring model.** Verdict is a boolean + findings; no weighted categories, no 85/100 threshold, no critical/hard/warning/advisory tiers required by the directive's acceptance policy. | `engine/qa/creative.py`, `engine/config.py::qa_max_creative_revisions` |
| H4 | **Revision is whole-spec replan.** Creative revision re-prompts the director for a full new storyboard rather than scene-level targeted repair; only text-based findings exist, no asset/audio/transition repair paths. | `engine/orchestration/worker.py` (revision stage) |
| H5 | **No contact sheet.** Frames are sampled to `qa/sampled_frames/` but no contact-sheet artifact is produced for human review or QA reports. | `engine/qa/creative.py::sample_frames` |
| H6 | **Sound identity absent.** Music is a single procedural bed; no SFX families, no audio events tied to visual events, no strategic silence. | `engine/audio/music.py` (48 lines) |
| H7 | **VideoSpec has no evolution strategy.** `spec_version: Literal["1"]` with no versioning/compat plan for the scene-family extension the directive requires; discriminated unions exist but adding families will change stored-job semantics. | `engine/animation/scene_spec.py` |

### Medium

| # | Finding | Evidence |
|---|---------|----------|
| M1 | Per-scene `npx remotion render` spawns a full browser per scene (~2–4 s overhead each); no bundle reuse or concurrency knobs. Matters for 10+ scene jobs. | `engine/rendering/remotion_renderer.py` |
| M2 | Image-generation assets exist (`engine/assets/`) but typography/2D scene payloads cannot reference them; only Blender objects carry `asset_id`. | `engine/animation/scene_spec.py`, `engine/assets/planner.py` |
| M3 | No render profiles (fast preview / standard / high) despite directive Phase 17; Blender defaults to CPU Cycles which is impractical at 1080p without GPU. | `engine/animation/scene_spec.py::BlenderRenderSettings` |
| M4 | Observability: structured logs with job/stage/scene extras exist, but no stage-duration metrics, LLM-call tracking, or QA-outcome aggregation. | `engine/orchestration/worker.py` |
| M5 | Documentation gap: no brand bible, scene-family docs, QA-model docs, revision-system docs, or showcase guide; README is accurate but Windows-PSX-first. | `README.md`, `docs/architecture.md` |
| M6 | `renderer_version: "pipeline-1"` is hard-coded instead of derived. | `engine/rendering/pipeline.py` |

### Low

| # | Finding | Evidence |
|---|---------|----------|
| L1 | `extract_json` mishandles a ```` ```json ```` fence with prose on the same line. | `engine/director/storyboard.py` |
| L2 | `engine/qa/creative.py` imports private `_tool_paths` from `ffmpeg.py`. | cross-module private import |
| L3 | `README.md` leads with PowerShell; Linux/macOS setup is secondary. | `README.md` |

## Advertised-vs-actual gaps

1. Creative QA docstring claims frame review (C1) — frames are sampled but never reviewed.
2. README "Validate" step describes AI creative review accurately, but nothing validates **visual** output (covered by C1/C2).

## Recommended phase mapping (implementation order)

1. **Phase 1 (Brand system)** — `engine/creative/brands/loop_lore/v1/` tokens + bundled fonts + TS/TS token export; fixes C3.
2. **Phase 2+3 (Components & scene families)** — reusable Remotion library; new scene families behind validated Pydantic payloads; fixes C2, H1.
3. **Phase 4 (Spec contracts)** — versioned VideoSpec with discriminated scene unions, backwards-compatible stored jobs; fixes H7.
4. **Phase 5 (Director)** — narrative understanding → family selection; fixes C4.
5. **QA upgrade (directive Phases 10/13)** — frame-submitting vision review, scoring model, contact sheets; fixes C1, H3, H5.
6. **Phase 11/12 (Revision & orchestration polish)** — scene-level repair; fixes H4.
7. **Phases 13–18** — security pass, observability, showcase (with a documented 2D variant — no GPU here), tests, docs.

Explicitly out of scope per directive: Modal deployment, n8n, publishing integrations, new queues/brokers.
