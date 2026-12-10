import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { color } from "../brand/tokens";
import { seededFloats } from "../lib/motion";

export const CameraMove: React.FC<{
  seed?: string;
  drift?: number;
  zoom?: number;
  children: React.ReactNode;
}> = ({ seed = "camera", drift = 28, zoom = 0.05, children }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const t = durationInFrames > 1 ? frame / (durationInFrames - 1) : 0;
  const eased = t * t * (3 - 2 * t);
  const randoms = seededFloats(seed, 2);
  const dx = (randoms[0] - 0.5) * 2 * drift * eased;
  const dy = (randoms[1] - 0.5) * 2 * drift * eased;
  const scale = 1 + zoom * eased;
  return (
    <AbsoluteFill style={{ overflow: "hidden" }}>
      <AbsoluteFill
        style={{ transform: `translate3d(${dx}px, ${dy}px, 0) scale(${scale})` }}
      >
        {children}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

export const ParallaxLayer: React.FC<{
  seed?: string;
  depth?: number;
  travel?: number;
  children: React.ReactNode;
}> = ({ seed = "layer", depth = 1, travel = 30, children }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const t = durationInFrames > 1 ? frame / (durationInFrames - 1) : 0;
  const randoms = seededFloats(seed, 2);
  const dx = (randoms[0] - 0.5) * 2 * travel * depth * t;
  const dy = (randoms[1] - 0.5) * 2 * travel * depth * t;
  return (
    <AbsoluteFill
      style={{ transform: `translate3d(${dx}px, ${dy}px, 0)` }}
    >
      {children}
    </AbsoluteFill>
  );
};

export const DepthBackdrop: React.FC<{ seed?: string }> = ({ seed = "depth" }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const t = durationInFrames > 1 ? frame / (durationInFrames - 1) : 0;
  const randoms = seededFloats(seed, 6);
  return (
    <AbsoluteFill style={{ overflow: "hidden" }}>
      {[0, 1, 2].map((layer) => {
        const depth = 0.4 + layer * 0.55;
        const x = 15 + randoms[layer * 2] * 70 + (randoms[layer] - 0.5) * 12 * depth * t;
        const y = 12 + randoms[layer * 2 + 1] * 70 + (randoms[layer + 3] - 0.5) * 10 * depth * t;
        const size = 34 + layer * 14;
        return (
          <div
            key={layer}
            style={{
              position: "absolute",
              left: `${x}%`,
              top: `${y}%`,
              width: `${size}%`,
              height: `${size}%`,
              borderRadius: "50%",
              background: `radial-gradient(circle, ${
                layer === 1 ? color("accent_secondary") : color("support_cyan")
              }22, transparent 70%)`,
              opacity: 0.35 - layer * 0.07,
              filter: `blur(${layer * 8}px)`,
            }}
          />
        );
      })}
    </AbsoluteFill>
  );
};
