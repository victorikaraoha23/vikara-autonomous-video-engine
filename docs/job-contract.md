# Stickman Job Contract v1

The only accepted input is strict JSON. Unknown fields are rejected. No scripts, ZIPs, arbitrary URLs, prompts, or executable payloads are accepted.

- Output: portrait 1080×1920, 30 FPS, H.264 MP4.
- Each shot: 45–90 frames (1.5–3 seconds).
- Maximum 30 scenes and 90 seconds total.
- Production target: 20–30 scenes, normally 60–90 seconds.
- Environments: corridor, apartment, subway, school, hospital, cabin, plane, office, motel.
- Characters: 1–5 per scene, normalized positions, bounded scale, fixed action enum.
- Captions: bounded text and frame timing.
- Audio: optional key under the configured local assets root; never a caller-provided filesystem path or URL.

Example:
```json
{
  "schema_version": "1.0",
  "job_id": "episode_0001",
  "title": "The last train",
  "scenes": [{
    "id": "scene_001",
    "duration_frames": 60,
    "environment": "subway",
    "camera": "push_in",
    "lighting": "cold_fluorescent",
    "characters": [{"id": "lead", "action": "idle"}],
    "captions": [{"text": "The last train had already left.", "start_frame": 4, "end_frame": 55}],
    "hud_location": "PLATFORM 3",
    "hud_time": "11:48 PM"
  }]
}
```

API: public `GET /health`; bearer-authenticated `POST /v1/jobs`, `GET /v1/jobs/{id}`, and `GET /v1/jobs/{id}/artifact`.
