# OpenMontage — Stickman Engine

A deterministic rendering service for one visual format: cinematic 2.5D Stickman videos.

## Fixed output and visual style
- Portrait 1080×1920 at 30 FPS; H.264 MP4.
- Flat 2D stickmen with thick dark outlines, dot eyes, no mouth, consistent proportions and a red identifying mark on the lead character.
- Procedural low-poly 3D environments, props, lighting, shadows and camera work from Blender.
- Remotion composites the 2D character, HUD and captions over Blender environment footage.
- FFmpeg muxes supplied narration; FFprobe validates the output.
- No AI image/video generation, arbitrary uploaded code, multi-style registry, database or social publishing integration.

## Responsibility boundary
n8n owns research, story/script/storyboard, narration generation, creative decisions, scheduling, creative QA and publishing. OpenMontage accepts a validated data-only scene spec, renders it, performs deterministic technical QA and returns the artifact. It does not call model APIs or publish content.

## Local prerequisites
Python 3.11+, Node.js 20+, Blender 4.x, FFmpeg and FFprobe on PATH.

## Local setup (PowerShell)
```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
cd renderer
npm install
npx remotion browser ensure
cd ..
Copy-Item .env.example .env
```

Set a random `OPENMONTAGE_API_TOKEN` of at least 32 characters in `.env`. Start the API with `uvicorn openmontage.api:app --host 127.0.0.1 --port 8000 --env-file .env`. Then run `$env:OPENMONTAGE_API_TOKEN = "your-32-plus-character-secret"` and `.scripts\render-local-pilot.ps1`.

See `docs/job-contract.md` for the JSON API contract.

## Rebuild gate
This is a clean, un-deployed baseline. CI runs a short Blender → Remotion → FFmpeg render smoke test. The real 60–90 second visual benchmark and frame-by-frame quality review must still pass before Modal or R2 deployment. The procedural environment builder is a foundation, not proof of final cinematic quality.
