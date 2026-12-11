"""Loop Lore brand v1: the complete machine-readable identity."""

from __future__ import annotations

from engine.creative.tokens import (
    ColorToken,
    CompositionTokens,
    FontFace,
    MotionTokens,
    Palette,
    SafeArea,
    SoundEvent,
    SoundTokens,
    TransitionToken,
    TransitionTokens,
    TypographyTokens,
)
from engine.creative.brand import BrandTokens

PALETTE = Palette(
    background_base=ColorToken(hex="#fbf6ef", role="default scene background, warm bright paper"),
    background_charcoal=ColorToken(hex="#ffffff", role="secondary background, panels and cards, flat white"),
    background_ink=ColorToken(hex="#1b1b2a", role="deep ink navy: silhouettes, vignettes, fades, contrast shapes"),
    surface_purple=ColorToken(hex="#efe8fb", role="soft lavender surfaces, cards, diagram panels"),
    text_primary=ColorToken(hex="#1b1b2a", role="primary ink text on bright backgrounds"),
    text_secondary=ColorToken(hex="#6b6b85", role="supporting text, labels, captions on bright"),
    text_on_light=ColorToken(hex="#101014", role="text on the brightest surfaces"),
    accent_primary=ColorToken(hex="#df1377", role="brand magenta: key highlights, progress, focal accents"),
    accent_secondary=ColorToken(hex="#8b5cf6", role="violet: concept nodes, energetic reveals"),
    accent_tertiary=ColorToken(hex="#7c3aed", role="deep purple: supporting shapes and depth layers"),
    support_cyan=ColorToken(hex="#22d3ee", role="electric cyan: data, connections, secondary highlights"),
    support_blue=ColorToken(hex="#4169e1", role="electric blue: secondary glow and gradient partner"),
    semantic_insight=ColorToken(hex="#e8b34b", role="gold: discoveries, insights, important conclusions"),
    semantic_tension=ColorToken(hex="#ff4d5e", role="red: tension, warning, negative feedback loops"),
    surface_light=ColorToken(hex="#f5f5f7", role="light surface background"),
    glow_weak="#33df1377",
    glow_strong="#66df1377",
)

TYPOGRAPHY = TypographyTokens(
    display=FontFace(family="Loop Lore Display", source="/fonts/SpaceGroteskVariable.woff2"),
    text=FontFace(family="Loop Lore Text", source="/fonts/InterVariable.woff2"),
    scale={
        "display": 96,
        "title": 76,
        "heading": 56,
        "data": 64,
        "body": 40,
        "label": 34,
        "caption": 34,
    },
    weights={"display": 700, "title": 700, "heading": 600, "data": 600, "body": 400, "label": 500, "caption": 400},
    line_heights={"display": 1.05, "title": 1.12, "heading": 1.15, "data": 1.1, "body": 1.35, "label": 1.3, "caption": 1.3},
    tracking_display_em=-0.02,
    max_title_lines=4,
)

COMPOSITION = CompositionTokens(
    width=1080,
    height=1920,
    fps=30,
    safe_area=SafeArea(
        top=240,
        bottom=320,
        left=96,
        right=96,
        caption_band_bottom=120,
        progress_bar_bottom=96,
    ),
    max_text_width=888,
)

MOTION = MotionTokens(
    entrance_seconds=0.5,
    exit_seconds=0.4,
    stagger_seconds=0.08,
    easing={
        "standard": [0.2, 0.8, 0.2, 1.0],
        "entrance": [0.16, 1.0, 0.3, 1.0],
        "exit": [0.4, 0.0, 0.6, 1.0],
        "emphasised": [0.34, 1.56, 0.64, 1.0],
    },
)

TRANSITIONS = TransitionTokens(
    supported=[
        TransitionToken(name="cut", duration_seconds=0.05, description="cinematic hard cut, effectively invisible"),
        TransitionToken(name="directional_wipe", duration_seconds=0.5, description="directional wipe with soft edge, follows reading direction"),
        TransitionToken(name="mask_reveal", duration_seconds=0.6, description="shape mask grows to reveal the next scene"),
        TransitionToken(name="scale_blend", duration_seconds=0.5, description="incoming scene scales down from 1.06 while fading in"),
        TransitionToken(name="light_sweep", duration_seconds=0.6, description="radial light accent sweeps across the cut point"),
    ]
)

SOUND = SoundTokens(
    music_volume=0.35,
    events=[
        SoundEvent(name="scene_enter", family="whoosh", description="soft whoosh aligned to a new scene's entrance"),
        SoundEvent(name="node_connect", family="ui_click", description="short click when a diagram edge completes"),
        SoundEvent(name="insight", family="impact_soft", description="low soft impact when a key conclusion lands"),
        SoundEvent(name="tension", family="riser", description="short riser building into a tense beat"),
        SoundEvent(name="tick", family="tick", description="discrete tick for step or sequence progression"),
        SoundEvent(name="sub_accent", family="low_frequency", description="low-frequency accent under important motion"),
    ],
)

LOOP_LORE_V1 = BrandTokens(
    brand="loop_lore",
    version="1",
    palette=PALETTE,
    typography=TYPOGRAPHY,
    composition=COMPOSITION,
    motion=MOTION,
    transitions=TRANSITIONS,
    sound=SOUND,
)
