"""Narration segmentation: allocate the script across the master timeline.

Sentences are distributed to scenes proportionally to scene durations, so the
same narration script and spec always produce the same segment plan.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from engine.animation.scene_spec import VideoSpec
from engine.animation.timeline import MasterTimeline

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


@dataclass
class NarrationSegment:
    scene_id: str
    text: str
    start_seconds: float


def split_sentences(text: str) -> list[str]:
    """Split narration text into non-empty sentences."""
    cleaned = " ".join(text.split())
    if not cleaned:
        return []
    parts = [part.strip() for part in _SENTENCE_END.split(cleaned)]
    return [part for part in parts if part]


def allocate_segments(
    narration_script: str, spec: VideoSpec, timeline: MasterTimeline
) -> list[NarrationSegment]:
    """Assign sentences to scenes, weighted by each scene's duration."""
    sentences = split_sentences(narration_script)
    if not sentences or not timeline.entries:
        return []
    weights = [entry.duration_frames for entry in timeline.entries]
    total_frames = sum(weights)
    counts: list[int] = []
    assigned = 0
    for index, weight in enumerate(weights):
        if index == len(weights) - 1:
            counts.append(len(sentences) - assigned)
            break
        share = round(len(sentences) * weight / total_frames)
        share = max(0, min(share, len(sentences) - assigned - (len(weights) - index - 1)))
        counts.append(share)
        assigned += share
    segments: list[NarrationSegment] = []
    cursor = 0
    for entry, count in zip(timeline.entries, counts):
        if count <= 0:
            continue
        text = " ".join(sentences[cursor : cursor + count])
        start = entry.start_frame / timeline.fps
        segments.append(
            NarrationSegment(scene_id=entry.scene_id, text=text, start_seconds=start)
        )
        cursor += count
    return segments
