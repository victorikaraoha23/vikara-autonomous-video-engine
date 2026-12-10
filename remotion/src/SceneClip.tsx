import React from "react";
import {
  AbsoluteFill,
  interpolate,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { ensureBrandFonts } from "./brand/fonts";
import { brand, color, fontStack, glow } from "./brand/tokens";

export type SceneProps = {
  scene: {
    scene_id: string;
    duration_seconds: number;
    title: string;
    subtitle?: string | null;
    background: "dark" | "light" | "gradient";
    animation: "fade_up" | "typewriter" | "zoom";
  };
  fps: number;
  width: number;
  height: number;
};

const type = brand.typography;
const safe = brand.composition.safe_area;

const BACKGROUNDS: Record<SceneProps["scene"]["background"], string> = {
  dark: color("background_base"),
  light: color("surface_light"),
  gradient: `linear-gradient(145deg, ${color("background_base")} 0%, ${color(
    "surface_purple",
  )} 55%, ${color("background_charcoal")} 100%)`,
};

const Title: React.FC<{
  text: string;
  animation: SceneProps["scene"]["animation"];
  isLight: boolean;
}> = ({ text, animation, isLight }) => {
  const frame = useCurrentFrame();
  const { durationInFrames, fps } = useVideoConfig();
  const entrance = Math.round(brand.motion.entrance_seconds * fps);
  const exit = Math.round(brand.motion.exit_seconds * fps);
  const fade = interpolate(
    frame,
    [0, entrance, durationInFrames - exit, durationInFrames],
    [0, 1, 1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
  );
  const translateY = interpolate(frame, [0, entrance], [55, 0], {
    extrapolateRight: "clamp",
  });
  const scale = interpolate(
    frame,
    [0, Math.round(fps * 0.6)],
    animation === "zoom" ? [0.85, 1] : [1, 1],
    { extrapolateRight: "clamp" },
  );
  const typedChars =
    animation === "typewriter"
      ? Math.floor((frame / Math.max(1, durationInFrames - fps)) * text.length)
      : text.length;
  const visibleTitle = text.slice(0, Math.max(1, typedChars));

  return (
    <div
      style={{
        position: "relative",
        maxWidth: brand.composition.max_text_width,
        textAlign: "center",
        fontFamily: fontStack(type.display),
        fontWeight: type.weights.title,
        fontSize: type.scale.title,
        lineHeight: type.line_heights.title,
        letterSpacing: `${type.tracking_display_em}em`,
        color: isLight ? color("text_on_light") : color("text_primary"),
        opacity: fade,
        transform: `translateY(${translateY}px) scale(${scale})`,
      }}
    >
      {visibleTitle}
    </div>
  );
};

export const SceneClip: React.FC<SceneProps> = ({ scene }) => {
  ensureBrandFonts();
  const frame = useCurrentFrame();
  const { durationInFrames, fps } = useVideoConfig();
  const isLight = scene.background === "light";

  const entrance = Math.round(brand.motion.entrance_seconds * fps);
  const exit = Math.round(brand.motion.exit_seconds * fps);
  const fade = interpolate(
    frame,
    [0, entrance, durationInFrames - exit, durationInFrames],
    [0, 1, 1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
  );

  return (
    <AbsoluteFill
      style={{
        background: BACKGROUNDS[scene.background],
        justifyContent: "center",
        alignItems: "center",
        paddingTop: safe.top,
        paddingBottom: safe.bottom,
        paddingLeft: safe.left,
        paddingRight: safe.right,
      }}
    >
      {scene.background === "gradient" ? (
        <AbsoluteFill
          style={{
            opacity: 0.18,
            backgroundImage: `radial-gradient(circle at 20% 25%, ${color(
              "accent_primary",
            )} 0, transparent 32%), radial-gradient(circle at 80% 75%, ${color(
              "support_blue",
            )} 0, transparent 35%)`,
          }}
        />
      ) : null}
      <Title text={scene.title} animation={scene.animation} isLight={isLight} />
      {scene.subtitle ? (
        <div
          style={{
            position: "absolute",
            bottom: safe.caption_band_bottom,
            left: safe.left,
            right: safe.right,
            textAlign: "center",
            fontFamily: fontStack(type.text),
            fontWeight: type.weights.caption,
            fontSize: type.scale.caption,
            lineHeight: type.line_heights.caption,
            color: isLight ? color("text_on_light") : color("text_secondary"),
            opacity: fade * 0.85,
          }}
        >
          {scene.subtitle}
        </div>
      ) : null}
      <div
        style={{
          position: "absolute",
          bottom: safe.progress_bar_bottom,
          left: 80,
          right: 80,
          height: 5,
          background: "rgba(127,127,127,.25)",
        }}
      >
        <div
          style={{
            height: "100%",
            width: `${(frame / Math.max(1, durationInFrames)) * 100}%`,
            background: color("accent_primary"),
            boxShadow: `0 0 12px ${glow("glow_weak")}`,
          }}
        />
      </div>
    </AbsoluteFill>
  );
};

export const brandVersion = `${brand.brand}@${brand.version}`;
