# Architecture

n8n owns research, story/script/storyboard, voice generation, creative QA, scheduling and publishing. It sends an authenticated versioned JSON scene spec and approved audio asset key.

OpenMontage performs only deterministic rendering:
1. FastAPI validates and queues a bounded job.
2. Blender builds and renders the 3D environment pass.
3. Remotion composites the 2D Stickman, HUD and captions.
4. FFmpeg muxes supplied narration and encodes H.264.
5. FFprobe verifies dimensions and frame rate.
6. The API returns status and an artifact.

Future hosting, only after local proof: Modal job runtime and Cloudflare R2 artifact storage. The engine does not connect to Neon/Postgres or Redis, call model APIs, or publish content. The current local file job store is development-only; production Modal state/storage adapters remain a later implementation phase.
