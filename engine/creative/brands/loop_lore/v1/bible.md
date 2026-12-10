# Loop Lore Visual Bible — v1

Loop Lore is a short-form educational brand about psychology, human behaviour,
cognitive experiences, and the science behind everyday experiences. Every video
must look like it comes from the same professional motion-design studio:
curious, intelligent, cinematic, modern, scientific without being academic.

This bible is the human-readable form of `theme.py`. The machine-readable
tokens in `theme.py` are the single source of truth; renderers consume those
tokens and must never hard-code brand styles. This document explains intent,
not replacement values.

## A. Brand identity

- Curious and thought-provoking; every scene earns attention, never begs for it.
- Intelligent and scientific: precision in wording, diagrams, and data.
- Cinematic: controlled depth, restrained glow, deliberate camera-like motion.
- Expressive but never chaotic; one focal idea per scene.
- Consistent across Remotion and Blender through the shared token set.

## B. Colour system

Dark editorial palette. Scenes reference **semantic roles**, never arbitrary hex.

| Role | Hex | Use |
|------|-----|-----|
| background_base | `#0b0b10` | default near-black scene background |
| background_charcoal | `#16161f` | panels, secondary fills |
| background_ink | `#050508` | deepest depth layers, vignettes |
| surface_purple | `#221a38` | subtle dark purple surfaces, diagram panels |
| text_primary | `#f4f4f8` | primary text on dark |
| text_secondary | `#a7a7bd` | labels, captions, supporting text |
| text_on_light | `#101014` | text on light surfaces |
| accent_primary | `#df1377` | brand magenta: highlights, progress, focal accents |
| accent_secondary | `#8b5cf6` | violet: concept nodes, energetic reveals |
| accent_tertiary | `#7c3aed` | deep purple: supporting shapes, depth |
| support_cyan | `#22d3ee` | data, connections, secondary highlights |
| support_blue | `#4169e1` | secondary glow, gradient partner |
| semantic_insight | `#e8b34b` | gold: discoveries, insights, conclusions |
| semantic_tension | `#ff4d5e` | red: tension, warning, negative feedback loops |
| surface_light | `#f5f5f7` | light surface background |

Rules: use semantic colour roles; gold and red only for their meanings; keep
glow restrained (`glow_weak`/`glow_strong` alphas, never full-neon); maintain
contrast (primary text on base ≥ WCAG AA); the same roles map to Blender
materials via hex, and to Remotion via the exported token JSON.

## C. Typography

Two variable fonts, **bundled locally** (`remotion/public/fonts/`, OFL-licensed,
with licence files alongside). Rendering never fetches fonts from the internet.

- Display: Space Grotesk (family name in renderer: `Loop Lore Display`) —
  titles, headings, numbers.
- Text: Inter (`Loop Lore Text`) — body, labels, captions.

Scale (1080×1920): display 96, title 76, heading 56, data 64, body 40,
label 34, caption 34. Weights: display/title 700, heading/data 600, label 500,
body/caption 400. Line heights: display 1.05, title 1.12, heading 1.15,
body/caption 1.35. Display tracking −0.02 em. Titles wrap to at most 4 lines.

Rules: support dynamic text lengths without clipping (shrink-to-fit before
truncation); keep text inside safe areas; body text stays ≥ 34 px for mobile
readability; numbers use the display face for tabular clarity.

## D. Composition

9:16 vertical, 1080×1920, 30 fps default. Safe areas (px, per side):
top 240 (platform UI overlay), bottom 320 (captions + progress), left/right 96.
Caption band sits in the bottom 120 px of the safe area; progress bar at
bottom 96 px. Max text width 888 px. One focal point per scene; important
content never under platform overlays; consistent margins across scenes;
layered depth: background gradient → midground shapes → foreground content.

## E. Motion language

Durations: entrance 0.5 s, exit 0.4 s, stagger 0.08 s. Easing (cubic-bezier):
standard (0.2, 0.8, 0.2, 1.0), entrance (0.16, 1.0, 0.3, 1.0),
exit (0.4, 0.0, 0.6, 1.0), emphasised spring-approx (0.34, 1.56, 0.64, 1.0).

Grammar: smooth easing with controlled spring; intentional (never default)
overshoot; staggered reveals for grouped elements; masked transitions;
parallax depth; animated line drawing for diagrams; coordinated typography
movement; layered entrances/exits.

Forbidden: repetitive fade-up on every scene, random transitions, excessive
bounce, uncontrolled particles, constant motion for its own sake, cheap
typewriter effects, excessive zoom, arbitrary durations. Every animation has a
purpose. All timing derives from these tokens; frame-deterministic only.

## F. Transition language

Supported, configured per scene boundary — never the same transition forced
between every scene: `cut` (0.05 s), `directional_wipe` (0.5 s),
`mask_reveal` (0.6 s), `scale_blend` (0.5 s), `light_sweep` (0.6 s).

## G. Lighting and depth

Subtle atmospheric gradients from the base palette; controlled bloom via
`glow_weak`/`glow_strong`; radial light accents; soft shadows; layered depth
with background/foreground separation; restrained grain; selective vignette.
Everything must stay deterministic and performant (no per-frame randomness
without a seed).

## H. Sound identity

Music bed at `music_volume` 0.35. Event vocabulary (each tied to a visual
event): `scene_enter` (soft whoosh), `node_connect` (UI click on diagram edge
completion), `insight` (soft low impact on conclusions), `tension` (riser into
a tense beat), `tick` (step progression), `sub_accent` (low-frequency under
important motion). Strategic silence is part of the language: not every scene
needs an event.

## Evolution

Versioned as `loop_lore@1`. Additive token changes bump the minor version
documented here; breaking palette/type changes require `v2` and a compatibility
note. Renderers must keep working with any valid `BrandTokens` document.
