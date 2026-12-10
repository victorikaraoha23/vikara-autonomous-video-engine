import tokensJson from "./loop_lore.v1.json";

export type ColorRole =
  | "background_base"
  | "background_charcoal"
  | "background_ink"
  | "surface_purple"
  | "text_primary"
  | "text_secondary"
  | "text_on_light"
  | "accent_primary"
  | "accent_secondary"
  | "accent_tertiary"
  | "support_cyan"
  | "support_blue"
  | "semantic_insight"
  | "semantic_tension"
  | "surface_light";

export interface ColorToken {
  hex: string;
  role: string;
}

export interface Palette {
  [role: string]: ColorToken | string;
  glow_weak: string;
  glow_strong: string;
}

export interface FontFace {
  family: string;
  source: string;
}

export interface Typography {
  display: FontFace;
  text: FontFace;
  scale: Record<string, number>;
  weights: Record<string, number>;
  line_heights: Record<string, number>;
  tracking_display_em: number;
  max_title_lines: number;
}

export interface SafeArea {
  top: number;
  bottom: number;
  left: number;
  right: number;
  caption_band_bottom: number;
  progress_bar_bottom: number;
}

export interface Composition {
  width: number;
  height: number;
  fps: number;
  safe_area: SafeArea;
  max_text_width: number;
}

export interface Motion {
  entrance_seconds: number;
  exit_seconds: number;
  stagger_seconds: number;
  easing: Record<string, number[]>;
}

export interface Transition {
  name: string;
  duration_seconds: number;
  description: string;
}

export interface Sound {
  music_volume: number;
  events: { name: string; family: string; description: string }[];
}

export interface BrandTokens {
  brand: string;
  version: string;
  palette: Palette;
  typography: Typography;
  composition: Composition;
  motion: Motion;
  transitions: { supported: Transition[] };
  sound: Sound;
}

export const brand = tokensJson as unknown as BrandTokens;

export function color(role: ColorRole): string {
  const token = brand.palette[role];
  if (typeof token !== "object" || token === null || !("hex" in token)) {
    throw new Error(`Unknown palette role: ${role}`);
  }
  return token.hex;
}

export function glow(name: "glow_weak" | "glow_strong"): string {
  return brand.palette[name];
}

export function fontStack(face: FontFace): string {
  return `"${face.family}", "Arial", sans-serif`;
}
