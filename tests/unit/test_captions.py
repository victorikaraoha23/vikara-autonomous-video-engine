from __future__ import annotations

import pytest

from engine.animation.timeline import build_timeline
from engine.audio.captions import (
    CaptionSource,
    build_caption_events,
    build_srt,
    build_vtt,
)
from engine.audio.segments import allocate_segments, split_sentences
from engine.animation.scene_spec import VideoSpec


def _spec(
    durations: list[float], narration: list[str | None] | None = None
) -> VideoSpec:
    scenes = [
        {
            "type": "remotion_typography",
            "scene_id": f"scene_{i + 1:03d}",
            "duration_seconds": d,
            "title": f"Scene {i}",
            "background": "gradient",
        }
        for i, d in enumerate(durations)
    ]
    if narration is not None:
        for scene, text in zip(scenes, narration):
            if text is not None:
                scene["narration"] = text
    return VideoSpec.model_validate(
        {
            "title": "t",
            "width": 320,
            "height": 568,
            "fps": 30,
            "scenes": scenes,
        }
    )


def test_split_sentences():
    text = "One sentence here. Another follows! A question? Trailing words"
    assert split_sentences(text) == [
        "One sentence here.",
        "Another follows!",
        "A question?",
        "Trailing words",
    ]


def test_split_sentences_handles_whitespace():
    assert split_sentences("  A.   B.\n\nC. ") == ["A.", "B.", "C."]
    assert split_sentences("") == []


def test_allocate_segments_proportional_to_duration():
    spec = _spec([1.0, 3.0])
    narration = "One. Two. Three. Four."
    segments = allocate_segments(narration, spec, build_timeline(spec))
    assert len(segments) == 2
    assert segments[0].scene_id == "scene_001"
    assert segments[0].start_seconds == 0.0
    assert segments[1].scene_id == "scene_002"
    assert segments[1].start_seconds == 1.0
    total_sentences = len(segments[0].text.split(".")) + len(segments[1].text.split("."))
    assert total_sentences >= 4
    assert "Four." in segments[1].text


def test_allocate_segments_empty_text():
    spec = _spec([1.0])
    assert allocate_segments("", spec, build_timeline(spec)) == []


def test_allocate_segments_prefers_declared_bindings():
    spec = _spec(
        [1.0, 3.0],
        narration=["First part here.", "Second part goes to scene two."],
    )
    narration = "First part here. Second part goes to scene two."
    segments = allocate_segments(narration, spec, build_timeline(spec))
    assert [segment.text for segment in segments] == [
        "First part here.",
        "Second part goes to scene two.",
    ]
    assert segments[1].start_seconds == 1.0


def test_allocate_segments_falls_back_when_bindings_do_not_reconstruct():
    spec = _spec(
        [1.0, 3.0],
        narration=["Different text entirely.", "More mismatched words."],
    )
    narration = "One. Two. Three. Four."
    segments = allocate_segments(narration, spec, build_timeline(spec))
    assert "Four." in segments[-1].text


def test_allocate_segments_falls_back_when_a_binding_is_missing():
    spec = _spec(
        [1.0, 3.0],
        narration=["First part here.", None],
    )
    narration = "First part here. Second part."
    segments = allocate_segments(narration, spec, build_timeline(spec))
    assert len(segments) == 1
    assert "Second part" in segments[-1].text


def test_caption_events_word_weighted():
    source = CaptionSource(
        scene_id="scene_001", text="one two three four", start_seconds=1.0, duration_seconds=2.0
    )
    events = build_caption_events([source])
    assert len(events) == 1
    start, end, text = events[0]
    assert (start, end) == (1.0, 3.0)
    assert text == "one two three four"


def test_caption_chunks_never_break_short_sentences():
    events = build_caption_events(
        [
            CaptionSource(
                scene_id="scene_001",
                text="Five years old. No toys, no school, no home. This is childhood.",
                start_seconds=0.0,
                duration_seconds=6.0,
            )
        ]
    )
    texts = [text for _, _, text in events]
    assert texts[0] == "Five years old."
    assert texts[1] == "No toys, no school, no home."
    assert texts[2] == "This is childhood."


def test_caption_events_chunk_long_text():
    words = " ".join(f"w{i}" for i in range(16))
    source = CaptionSource(
        scene_id="scene_001", text=words, start_seconds=0.0, duration_seconds=4.0
    )
    events = build_caption_events([source])
    assert len(events) == 2
    assert events[0][1] == pytest.approx(events[1][0])


def test_srt_format():
    events = [(0.0, 1.5, "Hello world")]
    srt = build_srt(events)
    assert "1\n00:00:00,000 --> 00:00:01,500\nHello world" in srt


def test_vtt_format():
    events = [(0.0, 1.5, "Hello world")]
    vtt = build_vtt(events)
    assert vtt.startswith("WEBVTT")
    assert "00:00:00.000 --> 00:00:01.500" in vtt

