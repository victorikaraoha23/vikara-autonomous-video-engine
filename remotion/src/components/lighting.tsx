import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { lightingOverlay } from "../lib/shotContract";
import { FloatingParticles, LightRays } from "./atmosphere";

export const LightingOverlay: React.FC<{
  direction?: string;
}> = ({ direction = "ambient" }) => {
  const background = lightingOverlay(direction);
  if (background === "none") return null;
  return (
    <AbsoluteFill
      style={{
        background,
        pointerEvents: "none",
        mixBlendMode: "screen",
      }}
    />
  );
};

export const BackgroundActionLayer: React.FC<{
  action?: string;
  seed?: string;
}> = ({ action = "none", seed = "background-action" }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  if (action === "drifting") {
    return <FloatingParticles seed={seed} count={18} />;
  }
  if (action === "converging") {
    return <LightRays />;
  }
  if (action === "pulsing") {
    const phase = Math.sin((frame / Math.max(1, fps)) * Math.PI * 2 * 0.5);
    return (
      <AbsoluteFill
        style={{
          background:
            "radial-gradient(90% 70% at 50% 45%, rgba(255,255,255,0.06), transparent 65%)",
          opacity: 0.55 + 0.45 * phase,
          pointerEvents: "none",
        }}
      />
    );
  }
  return null;
};
