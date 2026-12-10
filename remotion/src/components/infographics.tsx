import React from "react";
import { useCurrentFrame, useVideoConfig } from "remotion";
import { brand, color, fontStack } from "../brand/tokens";
import { staggered } from "../lib/motion";

const text = brand.typography;

export const MetricCard: React.FC<{
  label: string;
  value: string;
  detail?: string | null;
  index: number;
}> = ({ label, value, detail, index }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const progress = staggered(index, frame, fps);
  const numeric = Number(value.replace(/[^0-9.]/g, ""));
  const suffix = value.replace(/^[^0-9]*[0-9.,]+/, "");
  const shown = Number.isFinite(numeric) && numeric > 0
    ? `${Math.round(numeric * progress)}${suffix}`
    : value;
  return (
    <div
      style={{
        flex: 1,
        opacity: progress,
        transform: `translateY(${(1 - progress) * 30}px)`,
        padding: "36px 30px",
        borderRadius: 20,
        background: color("surface_purple"),
        border: `2px solid ${color("accent_secondary")}44`,
        textAlign: "center",
      }}
    >
      <div
        style={{
          fontFamily: fontStack(text.display),
          fontWeight: text.weights.data,
          fontSize: text.scale.data,
          color: color("accent_primary"),
        }}
      >
        {shown}
      </div>
      <div
        style={{
          marginTop: 14,
          fontFamily: fontStack(text.text),
          fontWeight: text.weights.label,
          fontSize: text.scale.label,
          color: color("text_primary"),
        }}
      >
        {label}
      </div>
      {detail ? (
        <div
          style={{
            marginTop: 10,
            fontFamily: fontStack(text.text),
            fontSize: text.scale.caption,
            color: color("text_secondary"),
          }}
        >
          {detail}
        </div>
      ) : null}
    </div>
  );
};

export const ComparisonPanel: React.FC<{
  label: string;
  points: string[];
  accent: string;
  index: number;
}> = ({ label, points, accent, index }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const progress = staggered(index, frame, fps);
  return (
    <div
      style={{
        flex: 1,
        opacity: progress,
        transform: `translateY(${(1 - progress) * 30}px)`,
        padding: "34px 32px",
        borderRadius: 20,
        background: color("background_charcoal"),
        border: `2px solid ${accent}`,
        boxShadow: `0 0 24px ${accent}22`,
      }}
    >
      <div
        style={{
          fontFamily: fontStack(text.display),
          fontWeight: text.weights.heading,
          fontSize: text.scale.heading * 0.8,
          color: accent,
          marginBottom: 20,
        }}
      >
        {label}
      </div>
      {points.map((point, pointIndex) => (
        <div
          key={pointIndex}
          style={{
            marginTop: pointIndex === 0 ? 0 : 16,
            fontFamily: fontStack(text.text),
            fontSize: text.scale.body * 0.82,
            lineHeight: text.line_heights.body,
            color: color("text_primary"),
            opacity: staggered(index * 3 + 1 + pointIndex, frame, fps),
          }}
        >
          {point}
        </div>
      ))}
    </div>
  );
};

export const StepSequence: React.FC<{ steps: string[]; accent?: string }> = ({
  steps,
  accent,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 26, width: "100%" }}>
      {steps.map((step, index) => {
        const progress = staggered(index, frame, fps);
        return (
          <div
            key={index}
            style={{
              display: "flex",
              alignItems: "center",
              gap: 24,
              opacity: progress,
              transform: `translateX(${(1 - progress) * -40}px)`,
            }}
          >
            <div
              style={{
                width: 64,
                height: 64,
                borderRadius: 32,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                background: accent ?? color("accent_secondary"),
                color: color("background_ink"),
                fontFamily: fontStack(text.display),
                fontWeight: text.weights.data,
                fontSize: text.scale.data * 0.55,
                flexShrink: 0,
              }}
            >
              {index + 1}
            </div>
            <div
              style={{
                fontFamily: fontStack(text.text),
                fontWeight: text.weights.body,
                fontSize: text.scale.body * 0.9,
                color: color("text_primary"),
              }}
            >
              {step}
            </div>
          </div>
        );
      })}
    </div>
  );
};

export const InsightPanel: React.FC<{ quote: string; attribution?: string | null }> = ({
  quote,
  attribution,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const progress = staggered(1, frame, fps);
  return (
    <div
      style={{
        width: "100%",
        padding: "44px 48px",
        borderRadius: 24,
        background: color("surface_purple"),
        border: `3px solid ${color("semantic_insight")}`,
        boxShadow: `0 0 40px ${color("semantic_insight")}22`,
        opacity: progress,
        transform: `scale(${0.94 + progress * 0.06})`,
      }}
    >
      <div
        style={{
          fontFamily: fontStack(text.display),
          fontWeight: text.weights.heading,
          fontSize: text.scale.title * 0.78,
          lineHeight: text.line_heights.title,
          color: color("semantic_insight"),
          textAlign: "center",
        }}
      >
        {quote}
      </div>
      {attribution ? (
        <div
          style={{
            marginTop: 22,
            textAlign: "center",
            fontFamily: fontStack(text.text),
            fontSize: text.scale.label,
            color: color("text_secondary"),
          }}
        >
          — {attribution}
        </div>
      ) : null}
    </div>
  );
};

export const ScaleComparison: React.FC<{
  leftLabel: string;
  rightLabel: string;
  leftRatio: number;
  rightRatio: number;
}> = ({ leftLabel, rightLabel, leftRatio, rightRatio }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const total = leftRatio + rightRatio || 1;
  const progress = staggered(0, frame, fps);
  return (
    <div style={{ width: "100%" }}>
      <div
        style={{
          display: "flex",
          height: 72,
          borderRadius: 36,
          overflow: "hidden",
          border: `2px solid ${color("background_charcoal")}`,
        }}
      >
        <div
          style={{
            width: `${(leftRatio / total) * 100 * progress}%`,
            background: color("accent_primary"),
            transition: "none",
          }}
        />
        <div
          style={{
            width: `${(rightRatio / total) * 100 * progress}%`,
            background: color("support_blue"),
          }}
        />
      </div>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          marginTop: 18,
          fontFamily: fontStack(text.text),
          fontSize: text.scale.label,
          color: color("text_secondary"),
        }}
      >
        <span>{leftLabel}</span>
        <span>{rightLabel}</span>
      </div>
    </div>
  );
};
