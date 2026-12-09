from __future__ import annotations

from dataclasses import dataclass

from engine.animation.scene_spec import VideoSpec


@dataclass(frozen=True)
class TimelineEntry:
    scene_id: str
    scene_type: str
    start_frame: int
    end_frame: int
    duration_frames: int


@dataclass(frozen=True)
class MasterTimeline:
    fps: int
    width: int
    height: int
    entries: list[TimelineEntry]

    @property
    def total_frames(self) -> int:
        return sum(entry.duration_frames for entry in self.entries)

    @property
    def total_seconds(self) -> float:
        return self.total_frames / self.fps


def frames_for(duration_seconds: float, fps: int) -> int:
    return max(1, round(duration_seconds * fps))


def build_timeline(spec: VideoSpec) -> MasterTimeline:
    entries: list[TimelineEntry] = []
    cursor = 0
    for scene in spec.scenes:
        duration_frames = frames_for(scene.duration_seconds, spec.fps)
        entries.append(
            TimelineEntry(
                scene_id=scene.scene_id,
                scene_type=scene.type,
                start_frame=cursor,
                end_frame=cursor + duration_frames,
                duration_frames=duration_frames,
            )
        )
        cursor += duration_frames
    return MasterTimeline(
        fps=spec.fps, width=spec.width, height=spec.height, entries=entries
    )


def timeline_to_dict(timeline: MasterTimeline) -> dict:
    return {
        "fps": timeline.fps,
        "width": timeline.width,
        "height": timeline.height,
        "total_frames": timeline.total_frames,
        "total_seconds": timeline.total_seconds,
        "scenes": [
            {
                "scene_id": entry.scene_id,
                "scene_type": entry.scene_type,
                "start_frame": entry.start_frame,
                "end_frame": entry.end_frame,
                "duration_frames": entry.duration_frames,
            }
            for entry in timeline.entries
        ],
    }
