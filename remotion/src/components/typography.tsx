import React from "react";
import { useCurrentFrame, useVideoConfig } from "remotion";
import { brand, color, fontStack } from "../brand/tokens";
import { entranceProgress, staggered, exitProgress } from "../lib/motion";

const typeface = brand.typography;

export const Label: React.FC<{ text: string; accent?: boolean }> = ({
  text,
  accent = false,
}) => (
  <div
    style={{
      fontFamily: fontStack(typeface.text),
      fontWeight: typeface.weights.label,
      fontSize: typeface.scale.label,
      letterSpacing: "0.18em",
      textTransform: "uppercase",
      color: accent ? color("accent_primary") : color("text_secondary"),
    }}
  >
    {text}
  </div>
);

export const CinematicTitle: React.FC<{
  text: string;
  size?: number;
  accentWords?: string[];
}> = ({ text, size, accentWords = [] }) => {
  const frame = useCurrentFrame();
  const { durationInFrames, fps } = useVideoConfig();
  const settle = entranceProgress(frame, fps);
  const out = exitProgress(frame, durationInFrames, fps);
  const words = text.split(" ");
  return (
    <div
      style={{
        fontFamily: fontStack(typeface.display),
        fontWeight: typeface.weights.display,
        fontSize: size ?? typeface.scale.display,
        lineHeight: typeface.line_heights.display,
        letterSpacing: `${typeface.tracking_display_em}em`,
        color: color("text_primary"),
        opacity: Math.min(settle, out),
        textShadow: `0 0 60px ${color("background_ink")}`,
      }}
    >
      {words.map((word, index) => {
        const progress = staggered(index, frame, fps);
        const isAccent = accentWords.some(
          (candidate) => candidate.toLowerCase() === word.toLowerCase().replace(/[^a-z]/gi, ""),
        );
        return (
          <span
            key={`${word}-${index}`}
            style={{
              display: "inline-block",
              marginRight: "0.28em",
              transform: `translateY(${(1 - progress) * 40}px)`,
              opacity: progress,
              color: isAccent ? color("accent_primary") : undefined,
            }}
          >
            {word}
          </span>
        );
      })}
    </div>
  );
};

export const KineticText: React.FC<{ phrase: string; emphasis?: string[] }> = ({
  phrase,
  emphasis = [],
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const words = phrase.split(" ");
  return (
    <div
      style={{
        fontFamily: fontStack(typeface.display),
        fontWeight: typeface.weights.heading,
        fontSize: typeface.scale.heading,
        lineHeight: typeface.line_heights.heading,
        textAlign: "center",
        color: color("text_primary"),
      }}
    >
      {words.map((word, index) => {
        const progress = staggered(index, frame, fps);
        const emphasised = emphasis.some(
          (candidate) => candidate.toLowerCase() === word.toLowerCase().replace(/[^a-z]/gi, ""),
        );
        return (
          <span
            key={`${word}-${index}`}
            style={{
              display: "inline-block",
              marginRight: "0.26em",
              opacity: progress,
              transform: `translateY(${(1 - progress) * 28}px) scale(${
                emphasised ? 0.92 + progress * 0.08 : 1
              })`,
              color: emphasised ? color("accent_primary") : undefined,
            }}
          >
            {word}
          </span>
        );
      })}
    </div>
  );
};

export const HighlightedText: React.FC<{ text: string; highlight?: string }> = ({
  text,
  highlight,
}) => {
  if (!highlight || !text.toLowerCase().includes(highlight.toLowerCase())) {
    return <>{text}</>;
  }
  const index = text.toLowerCase().indexOf(highlight.toLowerCase());
  return (
    <>
      {text.slice(0, index)}
      <span style={{ color: color("semantic_insight") }}>
        {text.slice(index, index + highlight.length)}
      </span>
      {text.slice(index + highlight.length)}
    </>
  );
};

export const PullQuote: React.FC<{ quote: string; attribution?: string; gold?: boolean }> = ({
  quote,
  attribution,
  gold = false,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const settle = entranceProgress(frame, fps);
  return (
    <div
      style={{
        borderLeft: `6px solid ${gold ? color("semantic_insight") : color("accent_primary")}`,
        paddingLeft: 40,
        opacity: settle,
        transform: `translateX(${(1 - settle) * -30}px)`,
      }}
    >
      <div
        style={{
          fontFamily: fontStack(typeface.display),
          fontWeight: typeface.weights.heading,
          fontSize: typeface.scale.title,
          lineHeight: typeface.line_heights.title,
          color: color("text_primary"),
        }}
      >
        “{quote}”
      </div>
      {attribution ? (
        <div
          style={{
            marginTop: 28,
            fontFamily: fontStack(typeface.text),
            fontWeight: typeface.weights.label,
            fontSize: typeface.scale.label,
            color: color("text_secondary"),
          }}
        >
          — {attribution}
        </div>
      ) : null}
    </div>
  );
};

export const NumberReveal: React.FC<{ value: string; label?: string }> = ({
  value,
  label,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const settle = entranceProgress(frame, fps);
  const numeric = Number(value.replace(/[^0-9.]/g, ""));
  const suffix = value.replace(/^[^0-9]*[0-9.,]+/, "");
  const shown = Number.isFinite(numeric)
    ? `${Math.round(numeric * settle)}${suffix}`
    : value;
  return (
    <div style={{ textAlign: "center", opacity: settle }}>
      <div
        style={{
          fontFamily: fontStack(typeface.display),
          fontWeight: typeface.weights.data,
          fontSize: typeface.scale.data,
          color: color("accent_primary"),
        }}
      >
        {shown}
      </div>
      {label ? (
        <div
          style={{
            marginTop: 12,
            fontFamily: fontStack(typeface.text),
            fontWeight: typeface.weights.label,
            fontSize: typeface.scale.label,
            color: color("text_secondary"),
          }}
        >
          {label}
        </div>
      ) : null}
    </div>
  );
};
