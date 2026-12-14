from __future__ import annotations

import asyncio
import json
import os
import shutil
from pathlib import Path

from .schemas import JobSpec
from .store import JobStore


class RenderError(RuntimeError):
    pass


async def run_process(command: list[str], cwd: Path, timeout: int) -> str:
    process = await asyncio.create_subprocess_exec(
        *command, cwd=str(cwd), stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    try:
        output, _ = await asyncio.wait_for(process.communicate(), timeout=timeout)
    except TimeoutError:
        process.kill()
        await process.wait()
        raise RenderError(f"process timed out: {Path(command[0]).name}") from None
    text = output.decode("utf-8", errors="replace")
    if process.returncode:
        raise RenderError(f"{Path(command[0]).name} exited {process.returncode}: {text[-4000:]}")
    return text


async def render_job(spec: JobSpec, store: JobStore, data_dir: Path) -> None:
    job_dir = data_dir / "jobs" / spec.job_id
    work_dir = job_dir / "work"
    work_dir.mkdir(parents=True, exist_ok=True)
    renderer_dir = Path(os.environ.get("RENDERER_DIR", "renderer")).resolve()
    public_job_dir = renderer_dir / "public" / "jobs" / spec.job_id
    public_job_dir.mkdir(parents=True, exist_ok=True)
    scene_media: list[dict] = []
    cursor = 0
    store.update(spec.job_id, status="rendering", progress=0.01)

    try:
        for index, scene in enumerate(spec.scenes):
            output = work_dir / f"{scene.id}.mp4"
            props_file = work_dir / f"{scene.id}.json"
            props_file.write_text(json.dumps({
                "environment": scene.environment.value, "lighting": scene.lighting.value,
                "camera": scene.camera.value, "frames": scene.duration_frames, "fps": spec.fps,
            }), encoding="utf-8")
            blender_log = await run_process([
                os.environ.get("BLENDER_BIN", "blender"), "--background", "--python",
                str(Path("blender/render_environment.py").resolve()), "--",
                str(props_file), str(output),
            ], cwd=Path.cwd(), timeout=900)
            if not output.is_file():
                # Blender may append an animation frame-range suffix to FFmpeg
                # output names (for example: scene0001-0045.mp4). Normalize the
                # single matching render to the deterministic scene filename.
                candidates = sorted(
                    p for p in work_dir.glob(f"{scene.id}*.mp4")
                    if p.is_file() and p != output
                )
                if len(candidates) == 1:
                    candidates[0].replace(output)
                else:
                    found = sorted(p.name for p in work_dir.glob(f"{scene.id}*"))
                    raise RenderError(
                        f"Blender produced no unambiguous MP4 for {scene.id}; "
                        f"candidates={[p.name for p in candidates]}; "
                        f"files={found}; log={blender_log[-1500:]}"
                    )
            if output.stat().st_size < 10_000:
                raise RenderError(f"Blender output for {scene.id} is unexpectedly small")
            shutil.copy2(output, public_job_dir / output.name)
            scene_media.append({
                "id": scene.id, "src": f"jobs/{spec.job_id}/{output.name}",
                "from": cursor, "duration": scene.duration_frames,
                "characters": [c.model_dump(mode="json") for c in scene.characters],
                "captions": [c.model_dump(mode="json") for c in scene.captions],
                "hudLocation": scene.hud_location, "hudTime": scene.hud_time,
            })
            cursor += scene.duration_frames
            store.update(spec.job_id, progress=0.05 + 0.60 * (index + 1) / len(spec.scenes))

        props_file = work_dir / "remotion-props.json"
        props_file.write_text(json.dumps({
            "title": spec.title, "fps": spec.fps, "totalFrames": spec.total_frames,
            "scenes": scene_media,
        }), encoding="utf-8")
        silent_video = work_dir / "picture.mp4"
        await run_process([
            "npm", "exec", "--", "remotion", "render", "src/index.ts",
            "StickmanFilm", str(silent_video), f"--props={props_file}",
            "--codec=h264", "--fps=30", "--width=1080", "--height=1920",
        ], cwd=renderer_dir, timeout=1800)
        if not silent_video.is_file():
            raise RenderError("Remotion did not produce the composited picture")
        store.update(spec.job_id, progress=0.82)

        final_path = job_dir / "final.mp4"
        duration = f"{spec.total_frames / spec.fps:.3f}"
        command = [os.environ.get("FFMPEG_BIN", "ffmpeg"), "-y", "-i", str(silent_video)]
        if spec.narration_asset_key:
            root = Path(os.environ.get("OPENMONTAGE_ASSETS_DIR", "assets")).resolve()
            audio = (root / spec.narration_asset_key).resolve()
            if root not in audio.parents or not audio.is_file():
                raise RenderError("narration asset key is missing or outside the assets directory")
            command += ["-i", str(audio), "-map", "0:v:0", "-map", "1:a:0",
                        "-af", "apad", "-t", duration, "-c:a", "aac", "-b:a", "192k"]
        else:
            command += ["-map", "0:v:0", "-t", duration]
        command += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                    str(final_path)]
        await run_process(command, cwd=Path.cwd(), timeout=900)

        probe = await run_process([
            os.environ.get("FFPROBE_BIN", "ffprobe"), "-v", "error",
            "-show_entries", "stream=codec_type,codec_name,width,height,r_frame_rate:format=duration",
            "-of", "json", str(final_path),
        ], cwd=Path.cwd(), timeout=60)
        metadata = json.loads(probe)
        streams = metadata.get("streams", [])
        video = next((s for s in streams if s.get("codec_type") == "video"), None)
        audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
        if not video or video.get("width") != 1080 or video.get("height") != 1920:
            raise RenderError("technical QA failed: expected 1080x1920 video stream")
        if video.get("r_frame_rate") != "30/1" or video.get("codec_name") != "h264":
            raise RenderError("technical QA failed: expected H.264 at 30 FPS")
        if spec.narration_asset_key and not audio_stream:
            raise RenderError("technical QA failed: narration audio stream is missing")
        actual_duration = float(metadata.get("format", {}).get("duration", 0))
        if abs(actual_duration - spec.total_frames / spec.fps) > 0.25:
            raise RenderError("technical QA failed: output duration differs from requested timeline")
        store.update(spec.job_id, status="succeeded", progress=1.0,
                     artifact_key=str(final_path.relative_to(data_dir)))
    except Exception as exc:
        store.update(spec.job_id, status="failed", error_code="RENDER_FAILED",
                     error_message=str(exc)[:1000])
        raise
    finally:
        shutil.rmtree(public_job_dir, ignore_errors=True)
