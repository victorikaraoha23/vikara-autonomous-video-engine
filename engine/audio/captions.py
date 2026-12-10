"""Caption generation: synchronised SRT and WebVTT from narration segments.

Timing is estimated per caption chunk, weighted by word count, across each
scene's measured narration duration (or scene duration as a fallback).
"""

from __future__ import annotations

from dataclasses import dataclass

MAX_WORDS_PER_CAPTION = 8


@dataclass
class CaptionSource:
    scene_id: str
    text: str
    start_seconds: float
    duration_seconds: float


def _chunks(text: str) -> list[str]:
    words = text.split()
    return [
        " ".join(words[i : i + MAX_WORDS_PER_CAPTION])
        for i in range(0, len(words), MAX_WORDS_PER_CAPTION)
    ]


def build_caption_events(sources: list[CaptionSource]) -> list[tuple[float, float, str]]:
    """Turn per-scene narration into timed caption events."""
    events: list[tuple[float, float, str]] = []
    for source in sources:
        pieces = _chunks(source.text)
        if not pieces:
            continue
        total_words = sum(len(piece.split()) for piece in pieces)
        cursor = source.start_seconds
        for piece in pieces:
            span = source.duration_seconds * len(piece.split()) / total_words
            events.append((cursor, cursor + span, piece))
            cursor += span
    return events


def _timestamp(seconds: float, comma: bool) -> str:
    seconds = max(0.0, seconds)
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    rest = seconds % 60
    if comma:
        return f"{hours:02d}:{minutes:02d}:{rest:06.3f}".replace(".", ",")
    return f"{hours:02d}:{minutes:02d}:{rest:06.3f}"


def build_srt(events: list[tuple[float, float, str]]) -> str:
    lines: list[str] = []
    for index, (start, end, text) in enumerate(events, start=1):
        lines.append(str(index))
        lines.append(f"{_timestamp(start, True)} --> {_timestamp(end, True)}")
        lines.append(text)
        lines.append("")
    return "\n".join(lines)


def build_vtt(events: list[tuple[float, float, str]]) -> str:
    lines = ["WEBVTT", ""]
    for index, (start, end, text) in enumerate(events, start=1):
        lines.append(str(index))
        lines.append(f"{_timestamp(start, False)} --> {_timestamp(end, False)}")
        lines.append(text)
        lines.append("")
    return "\n".join(lines)
