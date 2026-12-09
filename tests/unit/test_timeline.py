from __future__ import annotations

from engine.animation.scene_spec import VideoSpec
from engine.animation.timeline import build_timeline, frames_for, timeline_to_dict


def _spec(durations: list[float], fps: int = 30) -> VideoSpec:
    scenes = []
    for i, d in enumerate(durations, start=1):
        scenes.append(
            {
                "type": "remotion_typography",
                "scene_id": f"scene_{i:03d}",
                "duration_seconds": d,
                "title": f"Scene {i}",
            }
        )
    return VideoSpec.model_validate(
        {"title": "t", "width": 1080, "height": 1920, "fps": fps, "scenes": scenes}
    )


def test_frames_for_rounds_to_nearest():
    assert frames_for(1.0, 30) == 30
    assert frames_for(2.5, 30) == 75
    assert frames_for(0.01, 30) == 1


def test_timeline_contiguity():
    timeline = build_timeline(_spec([1.0, 2.0, 0.5]))
    assert [e.start_frame for e in timeline.entries] == [0, 30, 90]
    assert [e.end_frame for e in timeline.entries] == [30, 90, 105]
    assert timeline.total_frames == 105
    assert timeline.total_seconds == 3.5


def test_timeline_to_dict_shape():
    payload = timeline_to_dict(build_timeline(_spec([1.0])))
    assert payload["total_frames"] == 30
    assert payload["scenes"][0]["scene_id"] == "scene_001"
    assert payload["scenes"][0]["scene_type"] == "remotion_typography"
