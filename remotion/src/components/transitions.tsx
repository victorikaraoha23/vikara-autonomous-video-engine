import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { brand, color } from "../brand/tokens";
import { easing } from "../lib/motion";

const NAMES = ["cut", "directional_wipe", "mask_reveal", "scale_blend", "light_sweep"] as const;
export type TransitionName = (typeof NAMES)[number];

export function transitionDuration(name: string): number {
  const transition = brand.transitions.supported.find((item) => item.name === name);
  if (!transition) {
    throw new Error(`Unknown transition: ${name}`);
  }
  return transition.duration_seconds;
}

export const SceneTransition: React.FC<{
  kind: TransitionName;
  direction: "in" | "out";
  children: React.ReactNode;
}> = ({ kind, direction, children }) => {
  const frame = useCurrentFrame();
  const { durationInFrames, fps } = useVideoConfig();
  const span = Math.max(1, Math.round(transitionDuration(kind) * fps));
  const raw =
    direction === "in"
      ? Math.min(1, frame / span)
      : Math.min(1, (durationInFrames - frame) / span);
  const t = easing("standard")(raw);

  if (kind === "directional_wipe") {
    if (direction === "out") {
      return (
        <div style={{ position: "relative", width: "100%", height: "100%" }}>
          {children}
          <AbsoluteFill
            style={{
              background: color("background_ink"),
              clipPath: `inset(0 0 0 ${t * 100}%)`,
            }}
          />
        </div>
      );
    }
    return (
      <div style={{ position: "relative", width: "100%", height: "100%" }}>
        <AbsoluteFill style={{ background: color("background_ink") }} />
        <div style={{ clipPath: `inset(0 0 0 ${(1 - t) * 100}%)`, position: "absolute", inset: 0 }}>
          {children}
        </div>
      </div>
    );
  }

  if (kind === "mask_reveal") {
    const radius = `${t * 150}%`;
    return (
      <div style={{ position: "relative", width: "100%", height: "100%" }}>
        {direction === "out" ? (
          <>
            {children}
            <AbsoluteFill
              style={{
                background: color("background_ink"),
                clipPath: `circle(${(1 - t) * 150}% at 50% 50%)`,
              }}
            />
          </>
        ) : (
          <>
            <AbsoluteFill style={{ background: color("background_ink") }} />
            <div style={{ clipPath: `circle(${radius} at 50% 50%)`, position: "absolute", inset: 0 }}>
              {children}
            </div>
          </>
        )}
      </div>
    );
  }

  if (kind === "scale_blend") {
    const scale = direction === "in" ? 1.06 - 0.06 * t : 1;
    const opacity = direction === "in" ? t : Math.pow(t, 1.5);
    return (
      <AbsoluteFill style={{ transform: `scale(${scale})`, opacity }}>
        {children}
      </AbsoluteFill>
    );
  }

  if (kind === "light_sweep") {
    const sweep = interpolate(frame, direction === "in" ? [0, span] : [durationInFrames - span, durationInFrames], [0, 1], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    });
    const fade = direction === "in" ? t : Math.pow(t, 1.2);
    return (
      <div style={{ position: "relative", width: "100%", height: "100%", opacity: fade }}>
        {children}
        <AbsoluteFill
          style={{
            background: `linear-gradient(${105 + sweep * 30}deg, transparent ${
              40 - sweep * 40
            }%, ${color("text_primary")}22 50%, transparent ${60 + sweep * 40}%)`,
            opacity: 1 - Math.abs(sweep - 0.5) * 2,
          }}
        />
      </div>
    );
  }

  return <AbsoluteFill style={{ opacity: direction === "in" ? Math.pow(t, 3) : Math.pow(t, 3) }}>{children}</AbsoluteFill>;
};
