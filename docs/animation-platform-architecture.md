# OpenMontage Animation Platform Architecture

**Status:** Proposed architecture baseline  
**Target branch:** `main` after review  
**Primary visual direction:** Ink Motion (hand-drawn line-art character animation)  
**Production boundary:** n8n plans; OpenMontage validates, renders, verifies and delivers.

## 1. Product objective

OpenMontage is a deterministic animation and video-production engine. It must turn a detailed, declarative scene specification into a coherent finished video with expressive characters, physical interactions, purposeful environments, cinematography and synchronized sound.

The target is not merely to animate text or move figures between static poses. The engine must communicate intent through acting: anticipation, hesitation, weight, gesture, facial expression, follow-through and interaction with the environment.

The architecture extends the existing FastAPI, PostgreSQL, OMAS, Remotion, GSAP, Blender, FFmpeg and QA pipeline. It is not a rewrite.

## 2. Technology responsibilities

| Technology | Authoritative responsibility | Explicit boundary |
| --- | --- | --- |
| Remotion | Primary composition system and deterministic frame renderer | Does not make creative decisions or execute arbitrary model-generated source |
| GSAP | Coordinated multi-element choreography and timeline sequencing | Paused, seek-only timelines; no wall-clock playback or ticker-dependent state |
| SVG | Scalable 2D geometry for characters, props, environments and effects | Drawing substrate, not a character behaviour system |
| Ink Motion | OpenMontage-native 2D character construction, acting and motion subsystem | Owns character semantics and motion solvers, not final video assembly |
| Blender | Specialized 3D scenes, hero objects, depth and simulations where 2D is insufficient | Optional and scene-scoped; never a default requirement for ordinary scenes |
| Remotion Agent Skills | Development-time guidance for agents authoring Remotion compositions | Not installed in production workers and not a runtime dependency |
| FFmpeg / FFprobe | Media assembly, encoding, audio mix, caption burn-in and media probing | No scene-level creative or character animation logic |

Python/FastAPI remains responsible for the API, validation, job orchestration and worker lifecycle. PostgreSQL remains the production source of truth. OMAS remains the versioned boundary between creative intent and renderer execution.

## 3. End-to-end responsibility split

### n8n — Creative Director

n8n owns:
- Research and factual verification.
- Script, narration and story structure.
- Storyboard and narrative beats.
- Character intent, emotion and relationships.
- Per-shot visual direction, choreography and camera intent.
- Asset selection and scene-specific requirements.
- Review of returned QA findings and revision decisions.

n8n submits a validated declarative OMAS/VideoSpec payload. It does not submit executable JSX, JavaScript, Python, shell commands or arbitrary renderer code.

### OpenMontage — Execution and production

OpenMontage owns:
1. Capability discovery and strict specification validation.
2. Compilation of semantic scene instructions into trusted render plans.
3. Asset resolution and provenance.
4. Character, prop, environment, camera and effects execution.
5. Remotion/GSAP/SVG rendering, with selective Blender rendering.
6. FFmpeg post-production.
7. Technical and rendered-frame creative QA.
8. Bounded scene-level repair, audit trail and artifact delivery.

Unsupported instructions must return explicit capability or validation errors. The engine must not silently invent a different action or substitute creative intent.

## 4. Runtime architecture

The runtime has the following logical layers. These are boundaries, not a mandate to create a separate service for every layer.

### 4.1 OMAS specification and validator

OMAS is the external declarative contract. It describes what should happen, not how to execute arbitrary code.

A scene may describe:
- Character identity and visual profile.
- Starting pose and timed action cues.
- Acting intent and emotional state.
- Props, anchors, grasp/hold/release relationships.
- Environment and visual elements.
- Camera framing and movement.
- Effects and transitions.
- Narration, sound effects and music cues.

The validator checks supported capabilities, timing bounds, references, uniqueness, scene duration, interaction constraints and resource limits before a job consumes rendering capacity.

Additive optional fields must preserve validation and rendering of stored v1 specifications. Incompatible contract changes require an explicit new contract version.

### 4.2 Animation compiler

The compiler converts validated semantic instructions into a trusted, deterministic execution plan.

Responsibilities:
- Resolve semantic actions to registered character behaviours.
- Resolve prop interaction phases to supported attachment constraints.
- Convert normalized scene time to frame ranges.
- Resolve camera and effect instructions to known components.
- Check conflicting actions, missing targets and impossible timing.
- Produce explicit unsupported-capability diagnostics.

The compiler must not generate or evaluate arbitrary source code. It must not make undocumented creative substitutions.

### 4.3 Ink Motion character subsystem

Ink Motion is the primary 2D character style and character behaviour system. It should be implemented inside the existing animation architecture and exposed through stable OMAS capabilities.

Proposed internal modules:

| Module | Responsibility |
| --- | --- |
| Character model | Stable identity, proportions, scale, silhouette and style tokens |
| Drawing primitives | Ink strokes, limb contours, joints, hands, shoes and facial geometry |
| Skeleton and pose | Articulated joints, constraints, canonical poses and pose blending |
| Gait solver | Walking/running cycles, foot planting, swing paths and body weight |
| Acting | Anticipation, hesitation, gesture, posture, emotional transitions and follow-through |
| Face and expression | Eyes, brows, mouth and timed expression changes |
| Prop interaction | Grasp, hold, release, attachment anchors and object ownership |
| Secondary motion | Bounded springs, pendulums, cloth/hair/accessory motion and environmental response |
| Ensemble coordination | Relative character staging and supported character-to-character interactions |

The first adaptation target is the line-art-animation kit's dependency-free TypeScript techniques:
- Ink drawing primitives and limb contour construction.
- Gait solver, foot planting and minimum-jerk swing paths.
- Spring, pendulum and wind motion.
- Palette/time-of-day concepts where compatible with the brand system.

Treat the upstream repository as a reference implementation and source of selected reusable code, not as a second runtime. Audit source files, dependency requirements and license notices before copying code. Preserve required MIT notices and record provenance. Prefer small, tested adapters over importing its example app, build setup or MCP server into the production renderer.

The visual style must remain coherent with the Loop Lore brand system: off-white/charcoal base, restrained accent colours, readable silhouettes and consistent character proportions. Palette changes must use semantic brand tokens rather than hard-coded colours scattered through components.

### 4.4 Motion orchestration

Use frame-pure math for simple continuous motion and GSAP for coordinated choreography.

GSAP invariants:
- Timelines are paused at construction.
- Rendered state is derived by seeking to the requested frame.
- Never call play/restart or depend on the GSAP ticker.
- All start and end values are explicit.
- Any variation is seeded and deterministic.
- Each animated property has one owner.
- Timeline resources are disposed after use.

The current deterministic bridge in `remotion/src/lib/gsap.ts`, `choreography.ts` and `useGsapTimeline.ts` remains authoritative. Do not add another timeline framework.

### 4.5 SVG and Remotion rendering

SVG provides vector drawing for Ink Motion characters and 2D scene elements. Remotion owns composition, scene sequencing and frame rendering.

The renderer must be a pure function of the validated spec, assets, renderer version and frame number. The same job inputs must produce equivalent frames regardless of render order or worker scheduling.

Keep the current scene-family renderer and bundle reuse. New Ink Motion components should be introduced behind existing renderer abstractions rather than creating a parallel video pipeline.

### 4.6 Blender integration

Blender is reserved for shots where genuine 3D adds measurable value:
- Complex 3D hero objects.
- Spatial environments and camera moves that are materially difficult in 2D.
- Controlled simulations or 3D transformations.
- Special sequences that benefit from depth, lighting and perspective.

Blender scenes must use trusted, versioned templates and validated parameters. Blender should have a declared 2D fallback only when the specification explicitly permits that fallback. A fallback must be reported in the render manifest; it must never silently change the requested visual result.

### 4.7 Post-production and delivery

FFmpeg/FFprobe remain responsible for:
- Clip normalization and assembly.
- H.264 delivery encoding and pixel format.
- Narration, music and SFX mixing.
- Loudness normalization and clipping checks.
- Caption generation integration and burn-in.
- Thumbnail extraction and final media probing.

The API returns the MP4, thumbnail, captions, manifest and QA reports through existing job result and delivery mechanisms.

## 5. Agent development workflow

### Remotion Agent Skills

The official Remotion Agent Skills repository supports OpenCode and provides focused guidance for composition creation, markup, Studio preview, rendering, captions, documentation and multimedia.

Install from the `remotion/` directory using the official project command:

```bash
cd remotion
npx remotion skills add
```

Review the resulting skill files and commit only project-local agent instructions that are intended to be shared with contributors. Do not install skills into the production worker image.

### Line-art-animation skill

The upstream line-art-animation repository also includes a skill and reference guides for style, motion, scenes, verification and video rendering. Use those guides as development references for Ink Motion implementation.

Do not assume its plugin/MCP installation instructions are compatible with every OpenCode version. First inspect the skill format and test the simplest supported project-local skill installation. The production renderer must not depend on its MCP server or agent plugin.

### Agent implementation rules

- Read this architecture and the existing animation/QA docs before editing.
- Inspect the existing component and schema before introducing a new abstraction.
- Do not add animation frameworks that duplicate Remotion or GSAP.
- Keep changes small, typed, tested and backward compatible.
- Add pure unit tests for solvers and schema constraints.
- Add Remotion frame-order determinism tests.
- Render a real visual benchmark for every material character or interaction feature.
- Attach contact sheets, representative frames, render manifest and QA reports to the PR.
- Do not mark visual work complete based on passing unit tests alone.
- Use feature branches and reviewable PRs. Never merge without explicit human approval.

## 6. Quality system

Quality is enforced through layered gates. A high aggregate score cannot override a critical defect.

### Gate A — Specification validity

Block rendering when:
- An action or scene family is unsupported.
- Timing is invalid or contradictory.
- A prop interaction has no valid target/anchor.
- A required asset is missing or invalid.
- Camera or effect instructions exceed supported bounds.
- Required narration/audio/caption configuration is absent for the selected profile.

Return actionable field-level errors.

### Gate B — Deterministic animation correctness

Test:
- Frame-order independence (ascending, descending and shuffled frame requests).
- Stable character identity and proportions across frames.
- Valid joint geometry and bounded limb lengths.
- Foot planting and no unintended foot sliding during stance.
- Hand/object attachment during grasp and hold.
- No unintended object teleportation or detachment.
- No unintended pose discontinuities at cue boundaries.
- Bounded spring/secondary motion.
- No resource leaks from GSAP timelines.

Use geometry-level tests where possible and render-based tests for what geometry alone cannot establish.

### Gate C — Visual composition

Review actual rendered frames and sequences for:
- Clear subject hierarchy and silhouette readability.
- Character/prop contact and spatial continuity.
- Camera framing and safe areas.
- Consistent visual style, palette and character identity.
- Scene continuity and useful visual variety.
- No clipping, unintended overlap or illegible text.
- Scene action that visibly communicates the intended narrative beat.

### Gate D — Creative QA

The existing production policy remains authoritative:
- Vision-capable review of actual rendered frames.
- All eleven existing scorecard categories present.
- Weighted overall score at least 85.
- Every category at least 80.
- No critical, hard or major findings.
- Missing frames, missing categories or incomplete review fail closed.

The reviewer must receive scene intent, narration, shot/camera plan and actual frame samples. Text-only or storyboard-only review cannot certify rendered quality.

Add Ink Motion-specific diagnostics (acting readability, gait/contact quality, character consistency, interaction continuity) as evidence and targeted checks first. Do not change the production scorecard weights or thresholds until benchmark data justifies a deliberate scorecard revision.

### Gate E — Technical media QA

Retain the existing blocking technical checks for codec, dimensions, frame rate, pixel format, duration, audio presence, caption artifacts, black/frozen frames, loudness and output integrity. Validate final output with FFprobe and inspect required artifacts.

### Gate F — Repair and release

- Classify findings by severity, scene and timestamp.
- Repair the smallest affected scene or component first.
- Re-render affected scenes and dependent final assembly.
- Re-run relevant technical and creative checks.
- Keep bounded retries and a full revision audit trail.
- Do not deliver while any blocking issue remains.

Human review remains required for benchmark and style-acceptance decisions. Automated QA is a defect detector and consistency gate, not proof that a story is emotionally compelling.

## 7. Benchmark strategy

Use a fixed benchmark suite with versioned input specs and expected evidence.

### Benchmark 1 — Character locomotion
A character walks, stops, turns and resumes walking. Inspect foot planting, weight transfer, body bounce, silhouette and deterministic playback.

### Benchmark 2 — Phone interaction
A seated character notices a vibrating phone, hesitates, reaches, grasps, reads and reacts. Inspect hand attachment, prop path, arm choreography, timing, facial/body reaction and desk contact.

### Benchmark 3 — Emotional acting
The same character transitions through curiosity, concern and anxiety using face, posture, head movement, hands and secondary motion. Review whether the emotion reads without explanatory text.

### Benchmark 4 — Environment and cinematography
A character acts within a layered environment with a deliberate camera move and one visual metaphor. Inspect depth, composition, camera continuity and whether the metaphor communicates the intended concept.

Every benchmark records:
- Exact spec and asset versions.
- Source commit and renderer versions.
- Render profile, dimensions, FPS and duration.
- Technical QA report.
- Creative QA report.
- Contact sheet and sampled frames.
- Human review notes.
- Render duration and resource usage.

Compare new output against a baseline. Do not accept a visual regression merely because tests pass.

## 8. Incremental implementation roadmap

1. **Baseline and skill setup:** confirm PR #30 is in main; install Remotion Agent Skills in the Remotion development project; inspect the line-art skill and upstream license; record current benchmark output.
2. **Ink primitives:** adapt only required drawing primitives into an OpenMontage-owned module; add unit tests and visual samples.
3. **Gait and secondary motion:** implement/adapt foot planting, gait, springs and pendulums behind the current character interfaces.
4. **Acting and expression:** add timed facial/body acting, anticipation and follow-through.
5. **Interactions and ensembles:** extend bounded prop handling and then supported multi-character interactions.
6. **Cinematography and environments:** improve camera choreography, layered scenes, parallax and visual metaphors.
7. **Blender specialization:** add only benchmark-backed 3D templates and compositing needs.
8. **Production QA hardening:** add scene-level evidence, targeted repair and regression benchmarks.
9. **n8n production integration:** only after the engine reliably passes the benchmark suite.

Each phase ships as a separate feature branch and PR. Do not combine unrelated phases or merge automatically.

## 9. Explicit non-goals

- Replacing Remotion or GSAP.
- Importing anidoodle or another complete rendering engine.
- Building a universal animation editor.
- Executing arbitrary generated code on rendering workers.
- Using Blender for every scene.
- Introducing a physics engine before concrete interaction requirements justify it.
- Adding Rive, Lottie, Motion Canvas, anime.js or another overlapping framework without a demonstrated gap.
- Enabling automated social publishing before local visual quality is proven.

## 10. Definition of done

The architecture is considered implemented only when:
1. The Remotion and line-art development guidance is available to the engineering agent.
2. Ink Motion is an OpenMontage-owned, tested subsystem integrated with the existing renderer.
3. The locomotion, phone interaction and emotional acting benchmarks render deterministically.
4. Actual rendered evidence passes technical QA and the existing production creative scorecard.
5. Defects can be traced to scenes and repaired without unbounded full-video regeneration.
6. Existing stored VideoSpecs continue to validate and render.
7. No deployment or publishing claim is made until the relevant production infrastructure is separately verified.
