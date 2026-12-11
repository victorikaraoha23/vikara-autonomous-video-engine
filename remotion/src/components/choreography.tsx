import React, { useRef } from "react";
import { AbsoluteFill, useVideoConfig } from "remotion";
import { entranceChoreography } from "../lib/choreography";
import { useGsapTimeline } from "../lib/useGsapTimeline";

export const GsapReveal: React.FC<{
  children: React.ReactNode;
  delayFrames?: number;
  rise?: number;
  durationFrames?: number;
  style?: React.CSSProperties;
}> = ({ children, delayFrames = 0, rise = 24, durationFrames, style }) => {
  const ref = useRef<HTMLDivElement>(null);
  const { fps } = useVideoConfig();
  useGsapTimeline(
    (tl) => {
      if (!ref.current) return;
      entranceChoreography(tl, ref.current, { fps, delayFrames, rise, durationFrames });
    },
    [fps, delayFrames, rise, durationFrames],
  );
  return (
    <AbsoluteFill ref={ref} style={{ willChange: "transform, opacity", ...style }}>
      {children}
    </AbsoluteFill>
  );
};
