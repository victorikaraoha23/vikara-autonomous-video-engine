# Final Engineering Report — Master Directive (Production-Grade Engine Upgrade)

**Repo:** victorikaraoha23/vikara-autonomous-video-engine · **Branch merged:** `update-dev` via PR #12 · **Report covers directive work PR #12 plus the pre-existing production-encode work (PR #11), the owner's production-readiness pass (PR #13), and the post-directive update rounds in §27 (PRs #15–#19).**

**Status legend used throughout:**

- ✅ **Implemented and tested**
- 🟡 **Implemented but not fully tested**
- 🟠 **Partially implemented**
- ❌ **Not implemented**
- 🚫 **Blocked by environment**

---

## 1. Executive summary

The engine was upgraded from a working but creatively shallow pipeline (one real scene family, hard-coded styling, slideshow-style director output, QA that never looked at frames) into a brand-governed, self-inspecting production system. A versioned Loop Lore brand system now constrains every visual decision; eight validated motion-graphics scene families replaced title-card slideshows; the AI director plans in three stages (understand → narrative arc → per-beat treatment); creative QA reviews real rendered frames and accepts via a deterministic scorecard; rejections trigger a triaged revision system that repairs scenes in place with a full audit trail; observability exposes stage/LLM/render/QA metrics; Remotion bundling is cached and render profiles trade speed for quality. The whole system was proven end-to-end by a reference showcase: two Loop Lore topics rendered at 1080×1920 through the full pipeline with technical QA passing.

**Result: 338 tests passing at directive completion (366 after the owner's PR #13), zero failures, honest gaps documented in §23–24. Post-directive rounds (§27, PRs #15–#19) closed the narration gap, added storytelling contracts, and remediated the review findings — 530 tests passing.**

## 2. Initial architecture audit

Phase Zero produced `docs/audit/phase0-audit.md` (commit `0ae0877`): every engine module, CI workflow, and Remotion source read and classified.

- **4 Critical**: C1 creative QA reviewed plans, never frames; C2 one real scene family; C3 no brand system (hard-coded colors, system Arial, no bundled fonts); C4 director mapped sentences onto title cards.
- **7 High**: hard cuts only; sidecar-only captions; no scoring model; whole-spec revision replans; no contact sheet; no sound identity; no spec versioning discipline.
- **6 Medium, 3 Low**: bundle-per-render (M1), import-time side effects, config sprawl, test gaps, docs drift, etc.
- Each finding carried file-level evidence and a phase mapping; a "do not rewrite" list protected the working orchestration, checkpoints, and delivery stack.

✅ Implemented and tested (audit itself verified by the subsequent phases resolving each finding).

## 3. Existing weaknesses identified

See §2; the four critical weaknesses were the design drivers. Notably: renderers consumed raw model output for styling; there was no acceptance model for creative quality; revision meant regenerating everything (throwing away paid scene renders); and the pipeline had no self-observation. ✅

## 4. Architecture changes

- New packages: `engine/creative/` (brand system), `engine/showcase/` (reference specs), `engine/observability/` (metrics); new modules `engine/director/revision.py`, `engine/director/understanding.py`, `engine/qa/contact_sheet.py`, `engine/rendering/profiles.py`.
- `Scene` union extended with 8 validated family models; backwards compatibility mandatory — stored specs keep validating (enforced by tests).
- Remotion side: token loader (`src/brand/tokens.ts`), font loader, reusable component library, `FamilyScene` composition registered alongside legacy `SceneClip`.
- Worker QA stage rewritten: contact sheet → vision review → scorecard → triage → targeted repair or bounded replan, all audited.
- ✅ Implemented and tested (full suite + real-render integration tests).

## 5. Creative system implemented

- `load_brand("loop_lore", "1")` registry (LRU-cached, rejects unknown brands/versions).
- `engine/creative/brands/loop_lore/v1/theme.py`: 15 semantic palette roles, glow tokens (8-digit hex), Space Grotesk display + Inter text (families "Loop Lore Display"/"Loop Lore Text"), type scale, safe areas (incl. caption band / progress bar), motion tokens (entrance/exit/stagger + 4 bezier curves), 5 transitions, 6 sound events.
- `bible.md` Visual Bible (identity, colour, typography, composition, motion language, transitions, lighting/depth, sound identity).
- Export pipeline to `remotion/src/brand/loop_lore.v1.json` with a CI drift test — Python tokens are the single source of truth.
- Bundled fonts (variable woff2 + OFL licences) — no network at render time.
- ✅ Implemented and tested. 🟡 Sound tokens defined in the brand but not consumed by a renderer (see §24).

## 6. Scene families implemented

Eight motion-graphics families in `engine/animation/families.py`, each a strict Pydantic payload with validators: `cinematic_hook`, `kinetic_type`, `concept_diagram` (graph rules: unique/reachable nodes, no self/duplicate edges), `process_flow` (loop feedback), `comparison`, `quote_insight`, `atmospheric_metaphor`, `infographic`. Legacy `remotion_typography` and `blender_3d` unchanged. Per-scene transitions validated against brand vocabulary. Consecutive-family composition rule enforced at plan level. ✅ Implemented and tested (15+ dedicated unit tests, all 8 families smoke-rendered and frame-inspected during the phase, real-render integration test).

## 7. Remotion components implemented

`remotion/src/components/` — ~30 token-driven, seeded-random (mulberry32 + FNV-1a), frame-deterministic components across 7 modules: backgrounds (GradientField, RadialGlow, AtmosphericBackground, NoiseOverlay, Vignette), brand elements (BrandMark, SceneProgress, SectionIndicator, SafeAreaFrame, CaptionBlock, FadeThrough), typography (CinematicTitle, KineticText, PullQuote, NumberReveal, HighlightedText, Label), diagrams (ConceptDiagram radial/flow/layered, CircularProcess, FeedbackLoop, ConnectionLine), infographics (MetricCard, ComparisonPanel, StepSequence, InsightPanel, ScaleComparison), atmosphere (FloatingParticles, LayeredWaves, AbstractOrbit, LightRays, GeometricShapes, FocusPulse), transitions (5 kinds in/out, durations from tokens). `FamilyScene` dispatches by family; `tsc` clean. ✅ Implemented and tested.

## 8. Blender improvements

- Under the directive: 🟠 Partially implemented — pipeline dispatch and checkpoints already worked; the showcase is 2D-only because 🚫 no GPU is available for Cycles in this environment (Workbench renders CPU-side, but no showcase scene used 3D).
- By the owner (PR #13): all psychological hero templates rendered in CI, Workbench fixtures, Principled BSDF material fixes, frame-sequence detection, EGL/X11 CI libraries. ✅ in CI (owner's work).

## 9. AI Director improvements

- `ContentUnderstanding` (subject, thesis, audience, 1–5 takeaways, 2–8 emotional-arc beats, 0–5 claims to verify), `NarrativeStructure`, `NarrativeBeat` role→scene binding.
- System prompt rewritten to a three-stage creative-director pipeline; complete per-family JSON contract spliced into the plan contract; explicit prohibition of sentence→title-card mapping.
- Optional reasoning fields keep pre-upgrade plans validating (backwards compatible).
- Bounded schema repair re-prompt retained; `DirectorError` stays permanent by design.
- 🟡 Implemented and tested via fakes and validators — **no real LLM was available in this environment**, so the director's end-to-end behaviour with a live model is untested here (blocked-by-environment for the live-model path).

## 10. Asset pipeline improvements

Asset planning, validation, dedup, and provenance were already solid from earlier phases; the directive added brand-role colour resolution for geometry assets (consumed by `FamilyScene`). 🟠 Partially implemented under the directive (brand-role integration); the rest pre-existing. Owner's PR #13 additionally fixed geometry asset colors from brand roles and asset determinism in CI.

## 11. Audio improvements

Under the directive: 🟠 Partially — sound identity designed in the brand (6 sound events, music/mix tokens) but **no renderer consumes sound tokens yet**; showcase renders are silent because 🚫 no narration/TTS provider exists in this environment. Narration, music, ducked mix, and captions machinery is pre-existing (Phase 7) and provider-gated. Owner's PR #13 added procedural SFX (`engine/audio/sfx.py`), narration gating, silent-job preservation, and EBU R128 loudness measurement. Those are ✅ in their CI; not exercised with real audio in this sandbox.

**Post-directive (§27): ✅ resolved the narration gap.** PR #15 added a free neural TTS provider (`EdgeNarration` via edge-tts, no API key) and the showcase pipeline now runs the full audio stage (narration + music + SFX + captions muxed into the MP4); PR #16 added six narration tone presets and pitch-preserving scene-slot sync (ffmpeg `atempo`, bounded 1.35×); PR #19 hardened sync (source-take preservation, cache invalidation, loud failure on overruns).

## 12. Rendering improvements

- **Bundle reuse** (audit M1 fixed): Remotion project bundled once per source-state content digest, reused across scene renders; stale bundles pruned; automatic fallback to entry-point rendering; a real staging-path bug found via the showcase was fixed (absolute paths).
- **Render profiles**: `fast_preview` / `standard` / `high` (CRF 26/16/12, scale 0.5/1/1) per settings or per request; delivery encoding unaffected.
- Delivery master unchanged and QA-enforced: H.264 High@4.1, yuv420p 8-bit, CRF 17 `slow` normalization, +faststart (from PR #11).
- ✅ Implemented and tested (unit tests + real renders; bundle verified live).

## 13. QA improvements

- **Vision frame review**: `VisionProvider` protocol + `complete_with_images()` on both provider adapters; sampled real frames submitted when the provider supports vision; `frames_reviewed` flag with documented text-only fallback.
- **Contact sheets**: deterministic ffmpeg tiling with padding, stored per job with sampled per-scene frames.
- **Deterministic scorecard**: 9 weighted categories; accepted iff no blocking findings AND overall ≥ 85 AND every category ≥ 80; missing categories default to 80; severity model {critical, hard, major} blocking / {minor, warning, advisory} advisory.
- Technical QA gate retained: codec/resolution/fps/duration tolerance + strict `pix_fmt == yuv420p`.
- ✅ Implemented and tested with fakes; 🚫 live vision review not exercised here (no provider configured) — honest: the AI-review path is tested by simulation only.

## 14. Revision-system improvements

- Triage: scene-attributed blocking findings → **targeted scene repair**; global blocking → bounded **full replan** (fallback, not default); non-blocking → logged; nothing repairable or budget exhausted → explicit **human review**.
- `Director.repair_scenes`: re-prompts only the flagged scene, validates against the same strict union, forces the original scene_id, caps 4 scenes/attempt, never silently changes an unrepairable scene.
- Audit trail: `qa/revisions.json` + `qa_revision_attempt` job events (action, issues, scenes changed, failures, usage); `qa_human_review_required` event.
- Checkpoint synergy: untouched scenes keep their renders.
- ✅ Implemented and tested — including real-render integration tests of all three ladder paths.

## 15. Security improvements

Most security hardening predates the directive (PR #9/#10: SSRF-validated signed webhooks with host allowlists, HMAC signatures, signed short-lived download URLs, API-key auth, production fail-closed config, non-root read-only containers). Under the directive: no new attack surface added — model output stays pure data (validated payloads, no codegen), subprocess invocations unchanged and argument-list based, no secrets in repo, temp/staging dirs cleaned. ✅ preserved; directive added no new security features (none required).

## 16. Database migrations, if any

**None under the directive.** Existing Alembic head (`0006_webhooks`) unchanged; no destructive changes; no new tables required — revision audit lives in job events + JSON artifacts, metrics are in-process. ✅ (nothing to do, verified).

## 17. Dependencies added, removed or upgraded

**None added, removed, or upgraded by the directive work.** All new capability uses the existing stack (Pydantic v2, httpx, static_ffmpeg, Remotion 4). Fonts are bundled assets, not dependencies. (PR #13 added one worker requirement for loudness measurement — owner's change.) Post-directive, PR #15 added **edge-tts** to `requirements-worker.txt` / `requirements-dev.txt` (free neural TTS, no API key).

## 18. Tests executed and exact results

- **At directive completion (main `67dd01d`, PR #12):** `python -m pytest -ra` → **338 passed, 0 failed, 8 skipped** (junitxml-verified).
- **After owner's PR #13 (main `7f60457`):** **366 passed, 0 failed, 12 skipped** (junitxml-verified in this environment).
- **Post-directive rounds (§27):** 379 passed after PR #15 (speech + visual upgrade); 398 after PR #16 (tone presets + sync); 422 after PR #17 (storytelling contracts, incl. 44 new storyboard-gate tests); **530 passed, 13 skipped** after PR #19 (remediation), with `tsc --noEmit` clean and vitest **27–30 passed** on the Remotion side.
- Plus per-phase verification: `npx tsc --noEmit` clean; `remotion compositions` lists both compositions; every family smoke-rendered; contact sheets visually inspected.
- CI (owner's repo): ruff `--select F821`, pytest with Blender+ffmpeg+Chromium installed, tsc, composition validation, docker image builds.

## 19. Tests skipped and reasons

- **8 skips at directive completion / 12 after PR #13 / 13 after PR #19**: all Blender-gated (`blender_available()` gate) — the sandbox has no Blender binary; the same tests run in the owner's CI where Blender is installed via apt (PR #13 also installed the required EGL/X11 runtime libraries there). No other skips.

## 20. Showcase render location

Primary topic **"Why Your Brain Makes You Overthink Everything"** and variant **"Why You Forget a Name the Second You Hear It"**, both rendered through the full pipeline by `scripts/render_showcase.py` from `engine/showcase/loop_lore.py`:

- **Internet download (gofile, chosen delivery channel):**
  - Overthinking: https://gofile.io/d/OtkMpYh8
  - Names: https://gofile.io/d/GEXbDLQD
- **Permanent backup:** "Vikara Renders" document library (`openmontage-showcase-overthinking.mp3` / `openmontage-showcase-names.mp3`; rename to `.mp4`).
- **Regeneration:** `python scripts/render_showcase.py` (artifacts under `data/showcase/`, not committed).

## 21. Showcase technical metadata

| | Overthinking | Names |
|---|---|---|
| Duration | 29.50 s | 24.00 s |
| Resolution | 1080×1920 (9:16) | 1080×1920 |
| Codec / profile | H.264 High@4.1, yuv420p 8-bit | same |
| FPS | 30 | 30 |
| Bitrate | ~2518 kb/s (8.9 MB) | ~2523 kb/s (7.3 MB) |
| SHA-256 (prefix) | `ad6a7fb4b50503db…` | `82d0958769b5d047…` |
| MD5 | `10f5cf2fd3cfd192ba60a2ccc52303b3` | `84869d96d63ad57585ddf95c04b12768` |
| Scenes / families | 7 / 7 distinct | 6 / 6 distinct |
| Technical QA | **passed** | **passed** |

Render profile `standard`; bundle reused; both contact sheets visually reviewed (no clipping/overlap, consistent brand palette and typography, no rendering defects).

## 22. Creative QA report and scores

🚫 **Not scored by AI in this environment.** No LLM/vision provider is configured (`VIKARA_DIRECTOR_PROVIDER` unset), so `run_creative_review` was skipped and `creative_report.json` records `reviewed_by_ai: false` with the reason and the full human-review evidence (contact sheet + 7/6 sampled frames). The scorecard machinery (weights, thresholds, acceptance policy) is unit-tested with fakes and executed in the worker's real-render integration tests. Human visual inspection of the contact sheets found: all scenes distinct and readable, no clipping/overlap, consistent brand palette/typography, no rendering defects. **No numeric creative score is claimed.**

## 23. Known limitations

1. 🚫 No director/vision LLM in the sandbox: director path and creative scoring tested via fakes/validators only.
2. 🚫 No GPU: Cycles 3D infeasible; showcase is 2D (Workbench possible but unused).
3. ✅ **Resolved post-directive (PR #15):** edge-tts narration works locally with no API key; showcase renders now ship with narration, music, SFX, and captions. Live-provider director/vision review remains environment-gated.
4. 🟠 Sound tokens designed but not consumed by any renderer.
5. ✅ **Resolved post-directive (PRs #15–#16):** captions are generated from real fitted narration durations and muxed into the showcase MP4; scene-slot sync keeps speech inside each scene cut.
6. In-process metrics registry is per-process — multi-worker aggregation requires scraping each worker or log shipping.
7. Gofile hosting is best-effort permanence; library copies are the durable backup.

## 24. Remaining production blockers

1. **Configure real providers** in deployment (`VIKARA_DIRECTOR_PROVIDER`, narration/TTS, vision-capable model) — everything is built and gated for this; nothing to rewrite.
2. **Object storage + multi-host rendering** (pre-directive scope, documented in README): filesystem artifact store is local/Compose-only.
3. **Modal deployment / n8n orchestration / publishing** — explicitly cancelled by the directive; out of scope.
4. GPU worker if 3D/Cycles output is wanted at quality.
5. Owner's PR #13 items (loudness measurement, SFX, Blender CI) merged and CI-verified but not yet exercised against real narration audio in this environment. Post-directive (PRs #15–#19), real narration audio **is** exercised locally via edge-tts, including loudness-enforced mixing and the 71 s pilot re-render (technical QA 14/14).

## 25. Commit hashes

Directive work (PR #12, all merged to main):

| Phase | Commit |
|---|---|
| Phase Zero — audit | `0ae0877` |
| Phase One — brand system | `650d875` |
| Phase Two+Three — components + families | `57aacd0` |
| Phase Four+Five — spec contracts + director | `9d7a8c7` |
| QA upgrade — vision, scorecard, contact sheets | `48a866c` |
| Revision system | `0fbd3d1` |
| Observability + performance | `ff607f2` |
| Reference showcase (+ bundle-path fix) | `5405888` |
| Documentation | `67dd01d` |
| **Merge commit (main)** | **`46bbace`** |

Related: PR #11 (production encode quality) `2e4b5e3`, `c29510e`, merged `3703187`; owner's PR #13 (production readiness) merged as `7f60457`. Directive totals: **9 commits, 138 files changed, +13,581 / −975 lines.**

Post-directive rounds (§27, key commits on `main`):

| Round | Commits |
|---|---|
| PR #15 — speech + 2D visual upgrade | merge `04e409a`: edge narration, camera layer, neural motif, director rebalance, showcase audio |
| PR #16 — tone presets + scene-sync timing | merge `c28d3da`: `engine/audio/tones.py`, `engine/audio/sync.py` (idempotent `atempo` fitting) |
| PR #17 — storytelling contracts | merge `0526d67`: beat vocabulary, `ShotPlan`, narration binding, `storyboard_check.py`, 44 gate tests |
| PR #19 — remediation | GSAP lifecycle `df825fa`, shot execution `5101f12`, sync hardening `c5350ed`, plan validation `e35f89a`, fallback consistency `2284fb4`, character tension `cdda36c`, silence contract `8564a78`, binding-aware allocation `da8d309`, pilot rebalance `514bd97`, pilot findings `e81884c` |

## 26. Pull request URL

- **https://github.com/victorikaraoha23/vikara-autonomous-video-engine/pull/12** (merged)
- Related: [#11](https://github.com/victorikaraoha23/vikara-autonomous-video-engine/pull/11), [#13](https://github.com/victorikaraoha23/vikara-autonomous-video-engine/pull/13)
- Post-directive (§27): [#15](https://github.com/victorikaraoha23/vikara-autonomous-video-engine/pull/15), [#16](https://github.com/victorikaraoha23/vikara-autonomous-video-engine/pull/16), [#17](https://github.com/victorikaraoha23/vikara-autonomous-video-engine/pull/17), [#19](https://github.com/victorikaraoha23/vikara-autonomous-video-engine/pull/19) (all merged)

---

## 27. Post-directive update rounds (PRs #15–#19, all merged to `main`)

Five follow-on rounds landed after the directive closed, taking the suite from 366 to **530 passing tests**:

- **PR #15 — Speech + full 2D visual upgrade (merge `04e409a`).** `EdgeNarration` provider (edge-tts, free, no API key, OpenAI-style voice normalisation, bounded retries) wired as `narration_provider="edge"`. New Remotion camera layer (`CameraMove` seeded dolly/pan, `ParallaxLayer`, `DepthBackdrop`) and a `NeuralNetwork` atmospheric motif. Director rebalanced: kinetic_type capped at once per storyboard, visual-storytelling families preferred, plain text cards forbidden, back-to-back scenes must differ in family AND motif. Showcase now renders the full audio stage (narration + procedural music + SFX + captions) and muxes the mix into the MP4; technical QA requires audio. 379 tests passing.
- **PR #16 — Narration tone presets and scene-sync timing (merge `c28d3da`).** Six narration tone presets (`engine/audio/tones.py`) bundling verified edge-tts voices with pace multipliers, selectable per video or per render. `engine/audio/sync.py` fits every voiced segment into its scene slot with pitch-preserving `atempo` (bounded 1.35×), idempotent across retries via sidecar markers, with a small lead-in after each cut; captions timed from fitted durations; audio manifest records tone, delivery voice, and per-segment sync metadata. 398 tests passing.
- **PR #17 — Stage B storytelling contracts (merge `0526d67`).** Enum-validated beat vocabulary (10 canonical roles, legacy roles still validate); per-scene `ShotPlan` (shot type, camera movement, framing, subject/environment/background actions, lighting, color treatment, required intent); narration bindings that must reconstruct the script word-for-word in order; `fallback_family` for blender_3d scenes; structural storyboard gate inside `validate_plan` (beat coverage, shot-type diversity, narration fit at the tempo ceiling); worker writes `storyboard.json` before assets; director scene budget raised to 1–24 for 60–90 s pilots. 44 new gate tests; 422 tests passing.
- **PR #19 — Engine remediation (merge `0d11ad0`).** GSAP timelines build after refs mount, seek from the Remotion frame, and are killed on cleanup (mounted jsdom tests). Validated shot-plan execution contract (`shot_execution.py`, `shotPlan.ts`, `lighting.tsx`) translates the shot vocabulary into real renderer behavior — unsupported instructions surface errors/warnings and no AI-generated CSS/JSX reaches the renderer. Narration sync hardened: source takes preserved with hashes, cached fits invalidated on timing changes, double-fitting prevented, overruns fail permanently instead of silently overrunning. New production plans require complete beats, unique ids, full coverage, shot plans with intent, and valid bindings; legacy plans keep validating unchanged. Fallback family registry aligned with fallback scene types; all archetypes get contact shadows and `hesitating` gets tension; explicit empty `audio_events` means intentional silence; `allocate_segments` honors per-scene narration bindings; pilot scene 3 rebalanced (take 9.77 s could not fit its 7.0 s slot within the ceiling — now 8.0 s, total still 71 s). **530 tests passing, 13 skipped**; `tsc --noEmit` clean; vitest 27 passed; pilot re-render 71.00 s 1080×1920 with technical QA **14/14** (peak −2.2 dBFS, −16.0 LUFS, no black/frozen frames) and 24 sampled frames + contact sheet inspected. Known limitations recorded in `docs/pilot.md`.

---

**Classification summary:** Implemented and tested — brand system, scene families, component library, director contracts, QA scorecard + vision plumbing, revision system, observability, bundle reuse + profiles, showcase renders, docs; post-directive (§27): edge-tts narration with tone presets and scene-slot sync, storytelling contracts (beats, shot plans, narration binding, storyboard gate), remediation hardening, pilot re-render with technical QA 14/14. Implemented but not fully tested — live-model director behaviour, live vision review. Partially implemented — sound identity rendering, asset-pipeline brand integration (owner extended), Blender creative upgrades (owner completed in CI). Not implemented — Modal/n8n/publishing (explicitly cancelled). Blocked by environment — Cycles 3D, live LLM review.
