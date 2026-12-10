import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { brand, color, glow } from "../brand/tokens";
import { seededFloats } from "../lib/motion";

export const GradientField: React.FC<{ angle?: number }> = ({ angle = 145 }) => (
  <AbsoluteFill
    style={{
      background: `linear-gradient(${angle}deg, ${color(
        "background_base",
      )} 0%, ${color("surface_purple")} 55%, ${color("background_charcoal")} 100%)`,
    }}
  />
);

export const RadialGlow: React.FC<{
  x?: number;
  y?: number;
  radius?: string;
  accent?: string;
  opacity?: number;
}> = ({ x = 20, y = 25, radius = "32%", accent, opacity = 0.18 }) => (
  <AbsoluteFill
    style={{
      opacity,
      backgroundImage: `radial-gradient(circle at ${x}% ${y}%, ${accent ?? color(
        "accent_primary",
      )} 0, transparent ${radius})`,
    }}
  />
);

export const NoiseOverlay: React.FC<{ opacity?: number }> = ({ opacity = 0.04 }) => {
  const frame = useCurrentFrame();
  const dots = seededFloats("noise", 90);
  return (
    <AbsoluteFill style={{ opacity }}>
      {dots.map((dot, index) => (
        <div
          key={index}
          style={{
            position: "absolute",
            left: `${(dot * 100 + ((frame * (index % 3)) % 4)) % 100}%`,
            top: `${(dots[(index + 45) % dots.length] * 100 + ((frame * (index % 5)) % 3)) % 100}%`,
            width: 2,
            height: 2,
            borderRadius: 1,
            background: color("text_primary"),
          }}
        />
      ))}
    </AbsoluteFill>
  );
};

export const Vignette: React.FC<{ strength?: number }> = ({ strength = 0.55 }) => (
  <AbsoluteFill
    style={{
      background: `radial-gradient(ellipse at center, transparent 55%, ${color(
        "background_ink",
      )} 130%)`,
      opacity: strength,
    }}
  />
);

export const AtmosphericBackground: React.FC<{ seed?: string }> = ({ seed = "atmos" }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const drift = Math.sin((frame / fps) * 0.6) * 4;
  const breath = 0.16 + 0.05 * Math.sin((frame / (fps * 2)) * Math.PI * 2);
  const settle = Math.min(1, frame / Math.max(1, Math.round(brand.motion.entrance_seconds * fps)));
  const glowA = glow("glow_weak");
  return (
    <AbsoluteFill>
      <AbsoluteFill style={{ background: color("background_base") }} />
      <AbsoluteFill
        style={{
          opacity: breath * settle,
          backgroundImage: `radial-gradient(circle at ${28 + drift}% 24%, ${color(
            "accent_secondary",
          )} 0, transparent 40%), radial-gradient(circle at ${74 - drift}% 78%, ${glowA.slice(
            0,
            7,
          )} 0, transparent 45%)`,
        }}
      />
      <Vignette />
      <NoiseOverlay />
    </AbsoluteFill>
  );
};
