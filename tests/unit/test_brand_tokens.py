"""Brand system tests: registry, tokens, export consistency, bundled fonts."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from engine.creative.brand import brand_tokens_json, load_brand
from engine.creative.tokens import BrandTokens

REMOTION_BRAND_JSON = (
    Path(__file__).resolve().parents[2]
    / "remotion"
    / "src"
    / "brand"
    / "loop_lore.v1.json"
)
FONTS_DIR = Path(__file__).resolve().parents[2] / "remotion" / "public" / "fonts"


def test_load_registered_brand() -> None:
    tokens = load_brand("loop_lore", "1")
    assert tokens.brand == "loop_lore"
    assert tokens.version == "1"
    assert isinstance(tokens, BrandTokens)


def test_unknown_brand_rejected() -> None:
    with pytest.raises(KeyError, match="Unknown brand version"):
        load_brand("no_such_brand", "1")


def test_unknown_version_rejected() -> None:
    with pytest.raises(KeyError, match="Unknown brand version"):
        load_brand("loop_lore", "9")


def test_palette_roles_are_semantic() -> None:
    palette = load_brand("loop_lore").palette
    hex_values = [
        token.hex
        for token in (
            palette.background_base,
            palette.accent_primary,
            palette.semantic_insight,
            palette.semantic_tension,
        )
    ]
    assert len(set(hex_values)) == 4
    assert palette.hex_of("accent_primary") == "#df1377"
    with pytest.raises(KeyError, match="Unknown palette role"):
        palette.hex_of("not_a_role")


def test_semantic_colors_distinct_from_decorative() -> None:
    palette = load_brand("loop_lore").palette
    assert palette.semantic_insight.hex != palette.accent_primary.hex
    assert palette.semantic_tension.hex != palette.support_cyan.hex


def test_typography_uses_bundled_fonts() -> None:
    typography = load_brand("loop_lore").typography
    assert typography.display.family != typography.text.family
    assert typography.scale["title"] <= typography.scale["display"]
    assert typography.scale["caption"] >= 30
    assert typography.max_title_lines >= 1


def test_safe_areas_within_composition() -> None:
    composition = load_brand("loop_lore").composition
    safe = composition.safe_area
    assert safe.top + safe.bottom < composition.height
    assert safe.left + safe.right < composition.width
    assert safe.content_height(composition.height) > 0
    assert safe.caption_band_bottom < safe.bottom
    assert safe.progress_bar_bottom < safe.bottom


def test_transitions_and_sound_events_valid() -> None:
    tokens = load_brand("loop_lore")
    names = [t.name for t in tokens.transitions.supported]
    assert len(names) == len(set(names))
    assert tokens.transitions.duration_of("cut") < tokens.transitions.duration_of("mask_reveal")
    with pytest.raises(KeyError, match="Unknown transition"):
        tokens.transitions.duration_of("nope")
    event_names = [event.name for event in tokens.sound.events]
    assert len(event_names) == len(set(event_names))
    assert tokens.sound.event("insight").family
    with pytest.raises(KeyError, match="Unknown sound event"):
        tokens.sound.event("nope")


def test_export_json_matches_checked_in_renderer_file() -> None:
    tokens = load_brand("loop_lore", "1")
    assert brand_tokens_json(tokens) == REMOTION_BRAND_JSON.read_text(encoding="utf-8")


def test_exported_json_round_trips_to_valid_tokens() -> None:
    parsed = json.loads(REMOTION_BRAND_JSON.read_text(encoding="utf-8"))
    assert BrandTokens.model_validate(parsed).brand == "loop_lore"


@pytest.mark.parametrize(
    "filename",
    ["InterVariable.woff2", "SpaceGroteskVariable.woff2"],
)
def test_brand_fonts_are_bundled(filename: str) -> None:
    path = FONTS_DIR / filename
    assert path.exists(), f"missing bundled font: {path}"
    assert path.read_bytes()[:4] == b"wOF2"


def test_font_licences_are_bundled() -> None:
    for licence in FONTS_DIR.glob("OFL-*.txt"):
        text = licence.read_text(encoding="utf-8").lower()
        assert "license" in text or "licence" in text


def test_invalid_hex_rejected() -> None:
    tokens = load_brand("loop_lore").model_dump()
    tokens["palette"]["accent_primary"]["hex"] = "magenta"
    with pytest.raises(ValidationError):
        BrandTokens.model_validate(tokens)
