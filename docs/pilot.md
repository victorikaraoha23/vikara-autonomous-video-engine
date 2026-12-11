# Loop Lore Pilot — Why Your Brain Makes You Overthink Everything

The Stage H pilot is a complete 71-second episode authored as a hand-written
director plan (`examples/pilot_overthinking.plan.json`) and rendered through
the production pipeline: strict plan validation → storyboard gates → TTS
narration → music bed with beat-role intensity → SFX → scene rendering →
FFmpeg assembly → technical QA → frame sampling.

## The plan

The plan exercises the full storytelling vocabulary built in stages B–G:

- All ten narrative beat roles (hook → cta), each scene carried by a beat.
- Narration bound per scene; the bindings reconstruct the narration script
  word-for-word (validated by `ProductionPlan`).
- A `ShotPlan` on every scene (shot type, camera movement, framing, subject,
  lighting, colour treatment, visual intent).
- Nine scene families across ten scenes: `cinematic_hook`, three
  `character_scene`s (figure/shadow/outline archetypes, clock/door/mirror
  props), two `environment_scene`s (receding corridor, expanding maze), one
  `blender_3d` hero with a declared 2D fallback (`atmospheric_metaphor`),
  `concept_diagram` (the rumination loop), `quote_insight`, `kinetic_type`.
- Director-declared `audio_events` (impact/tick/whoosh) bound to visual
  moments, replacing semantic defaults in those scenes.
- No three consecutive scenes of the same family; no five consecutive shots
  of the same type (enforced by the storyboard gate).

Duration: 71.0 s · 1080×1920 · 30 fps · H.264 MP4.

## Rendering locally

The pilot renders with the standard pipeline entry points; no LLM provider is
needed because the plan is submitted spec-direct:

```bash
PYTHONPATH=. VIKARA_NARRATION_PROVIDER=edge \
VIKARA_RENDERER_LIB_PATH=<path-to>/remotion/.chrome-libs \
VIKARA_FONTCONFIG_PATH=<path-to-fontconfig> \
python3 - <<'EOF'
import json
from pathlib import Path
from engine.audio.production import plan_job_audio
from engine.director.storyboard import validate_plan
from engine.qa.technical import run_technical_qa
from engine.rendering.pipeline import render_video_spec

raw = json.loads(Path("examples/pilot_overthinking.plan.json").read_text())
plan = validate_plan(raw)
out = Path("pilot-out"); out.mkdir(exist_ok=True)
roles = {sid: b.role for b in plan.beats for sid in b.scene_ids}
manifest = plan_job_audio(plan.spec, plan.narration_script, "pilot", out, beat_roles=roles)
audio = Path(manifest["mix"]["file"]) if manifest.get("mix") else None
result = render_video_spec(plan.spec, out, audio_path=audio, captions_path=out / "captions.srt")
print(result["probed"])
print(run_technical_qa(plan.spec, out, audio_manifest=manifest)["passed"])
EOF
```

Environment notes (sandbox-specific):

- `VIKARA_NARRATION_PROVIDER=edge` selects the Edge TTS narration provider
  (default is `none`, which skips narration deliberately).
- `VIKARA_RENDERER_LIB_PATH` points at locally extracted Chromium runtime
  libraries (`libnss3.so`, `libnssutil3.so`, `libnspr4.so`, `libplc4.so`,
  `libplds4.so`, `libsmime3.so`, `libssl3.so`) when system NSS/NSPR is
  unavailable; the renderer prepends it to `LD_LIBRARY_PATH`.
- `VIKARA_FONTCONFIG_PATH` points at a minimal fontconfig tree; it is used by
  Remotion's browser and (since the caption burn fix) by `burn_subtitles`.

## Validation performed

- Structural: `validate_plan` + `storyboard_errors` + `storyboard_warnings`
  return clean (covered by `tests/unit/test_pilot_spec.py`, 7 tests).
- Technical QA on the rendered MP4: 13/13 checks pass, one warn
  (`black_frames`); peak −2.2 dBFS, −16.0 LUFS integrated, yuv420p, 30 fps,
  duration exact.
- Frame inspection: 24 frames sampled at scene entrances/mids/exits plus a
  contact sheet; opening hook, character + clock, corridor, door scene,
  expanding maze, loop reveal, rumination diagram, mirror scene, insight
  panel and kinetic close were each reviewed as images.

## Production bugs found and fixed during the pilot

1. **Limiter auto-level defeated the true-peak ceiling**
   (`engine/audio/mix.py`). `alimiter=limit=0.891` applies make-up gain by
   default (`level=true`), scaling a −1.0 dBFS true-peak signal back to
   0.0 dBFS — the technical QA clipping check failed on the first render.
   The limiter now runs with `level=disabled`; regression tests mix loud
   signals through FFmpeg and assert the peak stays under −0.9 dBFS.
2. **Caption burn-in silently produced no visible captions**
   (`engine/rendering/ffmpeg.py`). Two compounding defects: the
   `subtitles` subprocess did not receive `FONTCONFIG_PATH` (on machines
   without a system fontconfig, libass rendered nothing while reporting
   success), and `MarginV=250`/`FontSize=20` were interpreted against
   libass's default 288-unit PlayResY, placing captions near the top of the
   frame instead of the bottom caption band. `burn_subtitles` now converts
   brand canvas pixels (caption scale 34 px, band 120 px) to libass units
   and injects `FONTCONFIG_PATH` from settings; a regression test verifies
   bright caption pixels inside the bottom band.

## Honest limitations

- The `blender_3d` hero scene (scene 6) rendered through its declared 2D
  fallback in this environment because no Blender binary is available here;
  the manifest records `fallback_from: blender_3d`. On a machine with
  Blender the 3D version renders; the fallback is the designed behaviour.
- Creative QA vision review requires a vision-capable model provider, which
  this environment does not have; the frame inspection documented above was
  performed manually on sampled frames, not through the automated reviewer.
- Audio was validated by measurement (loudness, true peak, sync, segment
  fit), not by human listening; a listening pass remains part of pilot
  acceptance.
- Scene-boundary transitions dip through the near-black `background_ink`
  colour by design; `blackdetect` flags short dark sections at cuts. This
  reads as an intentional rhythmic dip, but it is worth revisiting if
  future episodes should flow without dips on `cut` transitions.
- The pilot was watched via sampled frames and technical probes in this
  environment; a full-frame-rate human review on target hardware is still
  recommended before publishing.
