import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { brand, color, fontStack } from "../brand/tokens";
import { entranceProgress, exitProgress } from "../lib/motion";

export const SafeAreaFrame: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const safe = brand.composition.safe_area;
  return (
    <AbsoluteFill
      style={{
        paddingTop: safe.top,
        paddingBottom: safe.bottom,
        paddingLeft: safe.left,
        paddingRight: safe.right,
      }}
    >
      {children}
    </AbsoluteFill>
  );
};

export const BrandMark: React.FC<{ opacity?: number }> = ({ opacity = 0.85 }) => (
  <div
    style={{
      position: "absolute",
      top: Math.round(brand.composition.safe_area.top * 0.55),
      left: brand.composition.safe_area.left,
      display: "flex",
      alignItems: "center",
      gap: 14,
      opacity,
    }}
  >
    <div
      style={{
        width: 18,
        height: 18,
        borderRadius: 9,
        background: color("accent_primary"),
        boxShadow: `0 0 14px ${color("accent_primary")}`,
      }}
    />
    <div
      style={{
        fontFamily: fontStack(brand.typography.display),
        fontWeight: brand.typography.weights.label,
        fontSize: brand.typography.scale.label,
        letterSpacing: "0.22em",
        color: color("text_secondary"),
      }}
    >
      LOOP LORE
    </div>
  </div>
);

export const SceneProgress: React.FC<{ progress: number }> = ({ progress }) => (
  <div
    style={{
      position: "absolute",
      bottom: brand.composition.safe_area.progress_bar_bottom,
      left: 80,
      right: 80,
      height: 5,
      background: "rgba(127,127,127,.25)",
    }}
  >
    <div
      style={{
        height: "100%",
        width: `${Math.min(100, Math.max(0, progress * 100))}%`,
        background: color("accent_primary"),
        boxShadow: `0 0 12px ${color("accent_primary")}44`,
      }}
    />
  </div>
);

export const SectionIndicator: React.FC<{ index: number; total: number }> = ({
  index,
  total,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const settle = entranceProgress(frame, fps);
  return (
    <div
      style={{
        position: "absolute",
        top: Math.round(brand.composition.safe_area.top * 0.55),
        right: brand.composition.safe_area.right,
        display: "flex",
        gap: 8,
        opacity: settle * 0.8,
      }}
    >
      {Array.from({ length: total }, (_, item) => (
        <div
          key={item}
          style={{
            width: item === index ? 28 : 10,
            height: 6,
            borderRadius: 3,
            background:
              item === index ? color("accent_primary") : "rgba(127,127,127,.35)",
          }}
        />
      ))}
    </div>
  );
};

export const FadeThrough: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const frame = useCurrentFrame();
  const { durationInFrames, fps } = useVideoConfig();
  const opacity = Math.min(entranceProgress(frame, fps), exitProgress(frame, durationInFrames, fps));
  return <AbsoluteFill style={{ opacity }}>{children}</AbsoluteFill>;
};

export const CaptionBlock: React.FC<{ text: string }> = ({ text }) => (
  <div
    style={{
      position: "absolute",
      bottom: brand.composition.safe_area.caption_band_bottom,
      left: brand.composition.safe_area.left,
      right: brand.composition.safe_area.right,
      textAlign: "center",
      fontFamily: fontStack(brand.typography.text),
      fontWeight: brand.typography.weights.caption,
      fontSize: brand.typography.scale.caption,
      lineHeight: brand.typography.line_heights.caption,
      color: color("text_secondary"),
    }}
  >
    {text}
  </div>
);
