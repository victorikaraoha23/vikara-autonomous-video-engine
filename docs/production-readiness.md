# Production readiness and quality profiles

## Quality profiles

Every newly created job receives an explicit `quality_profile`:

- `preview`: fast iteration; no production audio or creative-review acceptance gate.
- `standard`: technical QA remains mandatory; audio and AI creative review are optional.
- `production` (default): narration, a music bed, generated SRT/VTT captions, burned-in captions, and a vision-capable creative review are mandatory. A job is not completed if any requirement is missing or the creative scorecard fails.

The production profile requires a configured narration provider, director/QA provider with image input support, and FFmpeg built with the `subtitles` filter (libass). Configure `VIKARA_NARRATION_PROVIDER`, its model/key, `VIKARA_DIRECTOR_PROVIDER`, its model/key, and `VIKARA_QA_CREATIVE_REVIEW=true`. Use `quality_profile=standard` for legacy or intentionally silent jobs.

Pre-profile jobs already stored in PostgreSQL have no `quality_profile` field and are treated as `standard` for compatibility. New API requests default to `production`.

## Creative QA acceptance

Production acceptance is fail-closed:

- Every category score must be an integer from 0 to 100.
- Every category must be present; absent scores count as zero and block acceptance.
- The weighted overall score must be at least 85.
- Every category must be at least 80.
- Critical, hard, and major findings block acceptance.
- At least one rendered-frame review by a vision-capable provider is required.

The sampler extracts up to the configured maximum across scene entrances, midpoints, and exits. The contact sheet is a human-review artifact; the vision provider receives the individual sampled frames. A plan-only review is not evidence of rendered visual quality.

## Audio delivery

The production profile creates narration, a procedural music bed, scene-aware original sound accents, and synchronized captions. Captions are retained as SRT/VTT sidecars and burned into the final MP4 using FFmpeg/libass. Burn-in re-encodes video at H.264 CRF 17 and copies the audio stream.

The built-in SFX library currently supplies restrained whoosh, tick, and impact accents. The mix is loudness-normalized toward -16 LUFS with a -1 dBTP limiter; technical QA measures integrated loudness and peak level. Creative QA scores audio delivery integrity from these technical records and never claims to have listened to the soundtrack. These are procedural cues, not a substitute for a professionally licensed sound library or a human mix review. Dialogue intelligibility and final device playback still require listening tests.

## Blender and brand tokens

Blender scene colors are selected by semantic Loop Lore palette roles. Legacy raw hex color fields are ignored and resolve to the new semantic defaults. The trusted templates are `abstract_object_animation`, `thought_loop`, `neural_network`, `maze`, and `time_perception`. The model selects a template and bounded data only; it cannot submit Blender Python.

## Factual claims

The AI Director is instructed not to invent statistics, clinical diagnoses, study results, or named research findings. Unsourced claims are to be framed cautiously and surfaced in `claims_to_verify`. That field is a review queue, not an automatic source-verification system. The engine must not claim that a claim is externally verified unless a separate research/source-verification stage has actually supplied evidence.

## Schema versioning

`VideoSpec.spec_version` remains `1`. The changes in this PR are additive: new semantic color-role fields have defaults, and the renderer ignores legacy raw color fields. Existing persisted version-1 specs continue to validate.

Rules for future changes:

1. Additive optional fields with safe defaults may remain in version 1.
2. Any removed/renamed field, changed meaning, or incompatible union change requires a new version.
3. Implement and test an explicit version migration before accepting the new version.
4. Keep old-version fixtures in the test suite and verify stored job payloads can still be rendered.
5. Never silently reinterpret a field whose meaning changed.

## Verification boundary

CI can verify schemas, dependency installation, Python behavior, type-checking, and deterministic FFmpeg tests. A green CI run does not establish artistic quality. Before enabling autonomous publishing, render narrated examples with Blender available, inspect the actual MP4s and contact sheets, listen on headphones and a phone speaker, and review caption timing/readability.
