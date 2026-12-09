from __future__ import annotations

from engine.rendering.remotion_renderer import split_script


def test_splits_sentences():
    script = "Ideas become stories. Stories become motion! Is this real? Yes."
    assert split_script(script) == [
        "Ideas become stories.",
        "Stories become motion!",
        "Is this real?",
        "Yes.",
    ]


def test_caps_scene_count():
    script = " ".join([f"Sentence number {i}." for i in range(30)])
    assert len(split_script(script)) == 12


def test_handles_text_without_punctuation():
    assert split_script("one continuous thought") == ["one continuous thought"]


def test_empty_falls_back_to_stripped_script():
    assert split_script("   ") == [""]
