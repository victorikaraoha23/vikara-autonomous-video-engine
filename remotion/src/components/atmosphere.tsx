import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { color } from "../brand/tokens";
import { seededFloats } from "../lib/motion";

export const FloatingParticles: React.FC<{ seed?: string; count?: number }> = ({
  seed = "particles",
  count = 26,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const randoms = seededFloats(seed, count * 3);
  return (
    <AbsoluteFill>
      {Array.from({ length: count }, (_, index) => {
        const baseX = randoms[index * 3] * 100;
        const baseY = randoms[index * 3 + 1] * 100;
        const speed = 0.2 + randoms[index * 3 + 2] * 0.5;
        const x = baseX + Math.sin((frame / fps) * speed + index) * 3;
        const y = (baseY - ((frame / fps) * speed * 2)) % 100;
        const size = 3 + randoms[index * 3 + 2] * 6;
        return (
          <div
            key={index}
            style={{
              position: "absolute",
              left: `${(x + 100) % 100}%`,
              top: `${(y + 100) % 100}%`,
              width: size,
              height: size,
              borderRadius: size / 2,
              background: color("accent_secondary"),
              opacity: 0.25 + 0.2 * Math.sin((frame / fps) * speed + index),
              boxShadow: `0 0 ${size * 2}px ${color("accent_secondary")}44`,
            }}
          />
        );
      })}
    </AbsoluteFill>
  );
};

export const LayeredWaves: React.FC<{ accent?: string }> = ({ accent }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const waveColor = accent ?? color("accent_tertiary");
  return (
    <AbsoluteFill>
      {[0, 1, 2].map((layer) => {
        const phase = (frame / fps) * (0.5 + layer * 0.3) + layer * 2;
        const amplitude = 40 + layer * 22;
        const points = Array.from({ length: 13 }, (_, point) => {
          const x = (point / 12) * 1080;
          const y =
            1250 +
            layer * 130 +
            Math.sin(phase + (point / 12) * Math.PI * 2) * amplitude;
          return `${x},${y}`;
        }).join(" ");
        return (
          <svg
            key={layer}
            width={1080}
            height={1920}
            style={{ position: "absolute", inset: 0, opacity: 0.35 - layer * 0.08 }}
          >
            <polyline
              points={points}
              fill="none"
              stroke={waveColor}
              strokeWidth={3}
            />
          </svg>
        );
      })}
    </AbsoluteFill>
  );
};

export const AbstractOrbit: React.FC<{ seed?: string; count?: number }> = ({
  seed = "orbit",
  count = 3,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const randoms = seededFloats(seed, count * 2);
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", left: 540, top: 860 }}>
        {Array.from({ length: count }, (_, index) => {
          const radius = 240 + index * 130;
          const speed = (0.3 + randoms[index] * 0.4) * (index % 2 === 0 ? 1 : -1);
          const angle = (frame / fps) * speed * Math.PI * 2 + randoms[index + count] * 6;
          const dotSize = 10 + index * 4;
          return (
            <div key={index}>
              <div
                style={{
                  position: "absolute",
                  width: radius * 2,
                  height: radius * 2,
                  left: -radius,
                  top: -radius,
                  borderRadius: radius,
                  border: `1.5px solid ${color("background_charcoal")}`,
                }}
              />
              <div
                style={{
                  position: "absolute",
                  left: Math.cos(angle) * radius - dotSize / 2,
                  top: Math.sin(angle) * radius - dotSize / 2,
                  width: dotSize,
                  height: dotSize,
                  borderRadius: dotSize / 2,
                  background: index === 0 ? color("accent_primary") : color("support_cyan"),
                  boxShadow: `0 0 18px ${color("support_cyan")}55`,
                }}
              />
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

export const LightRays: React.FC<{ count?: number }> = ({ count = 7 }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return (
    <AbsoluteFill style={{ overflow: "hidden" }}>
      {Array.from({ length: count }, (_, index) => {
        const angle = -30 + (index / count) * 60 + Math.sin((frame / fps) * 0.3 + index) * 2;
        return (
          <div
            key={index}
            style={{
              position: "absolute",
              left: "50%",
              top: -400,
              width: 90,
              height: 2600,
              transformOrigin: "50% 0%",
              transform: `translateX(-50%) rotate(${angle}deg)`,
              background: `linear-gradient(to bottom, ${color(
                "accent_secondary",
              )}22, transparent 70%)`,
              opacity: 0.5,
            }}
          />
        );
      })}
    </AbsoluteFill>
  );
};

export const GeometricShapes: React.FC<{ seed?: string }> = ({ seed = "geo" }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const randoms = seededFloats(seed, 15);
  return (
    <AbsoluteFill>
      {Array.from({ length: 5 }, (_, index) => {
        const size = 120 + randoms[index] * 260;
        const rotation = (frame / fps) * (6 + randoms[index + 5] * 10) + randoms[index + 10] * 90;
        return (
          <div
            key={index}
            style={{
              position: "absolute",
              left: `${8 + randoms[index] * 70}%`,
              top: `${10 + randoms[index + 5] * 65}%`,
              width: size,
              height: size,
              border: `2px solid ${index % 2 === 0 ? color("accent_secondary") : color("support_cyan")}44`,
              borderRadius: index % 3 === 0 ? size / 2 : 24,
              transform: `rotate(${rotation}deg)`,
              opacity: 0.4,
            }}
          />
        );
      })}
    </AbsoluteFill>
  );
};

export const NeuralNetwork: React.FC<{ seed?: string; nodes?: number }> = ({
  seed = "network",
  nodes = 9,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const randoms = seededFloats(seed, nodes * 2 + 8);
  const points = Array.from({ length: nodes }, (_, index) => ({
    x: 110 + randoms[index * 2] * 860,
    y: 340 + randoms[index * 2 + 1] * 1240,
    size: 10 + randoms[index] * 14,
  }));
  const edges: Array<{ a: number; b: number }> = [];
  points.forEach((point, index) => {
    const near = points
      .map((other, otherIndex) => ({
        index: otherIndex,
        distance: Math.hypot(other.x - point.x, other.y - point.y),
      }))
      .filter((candidate) => candidate.index !== index)
      .sort((a, b) => a.distance - b.distance)
      .slice(0, 2);
    near.forEach((candidate) => {
      const key = `${Math.min(index, candidate.index)}-${Math.max(index, candidate.index)}`;
      if (!edges.some((edge) => `${Math.min(edge.a, edge.b)}-${Math.max(edge.a, edge.b)}` === key)) {
        edges.push({ a: index, b: candidate.index });
      }
    });
  });
  const pulseCount = Math.min(6, edges.length);
  return (
    <AbsoluteFill>
      <svg
        width={1080}
        height={1920}
        style={{ position: "absolute", inset: 0, opacity: 0.8 }}
      >
        {edges.map((edge, index) => {
          const a = points[edge.a];
          const b = points[edge.b];
          const flicker =
            0.3 + 0.25 * Math.sin((frame / fps) * (0.8 + (index % 3) * 0.3) + index);
          return (
            <line
              key={`edge-${index}`}
              x1={a.x}
              y1={a.y}
              x2={b.x}
              y2={b.y}
              stroke={color("support_cyan")}
              strokeWidth={2}
              opacity={flicker}
            />
          );
        })}
        {Array.from({ length: pulseCount }, (_, index) => {
          const edge = edges[(index * 3) % edges.length];
          const a = points[edge.a];
          const b = points[edge.b];
          const speed = 0.25 + randoms[nodes * 2 + index] * 0.35;
          const t = ((frame / fps) * speed + randoms[nodes * 2 + pulseCount + index]) % 1;
          const x = a.x + (b.x - a.x) * t;
          const y = a.y + (b.y - a.y) * t;
          return (
            <circle
              key={`pulse-${index}`}
              cx={x}
              cy={y}
              r={7}
              fill={color("accent_primary")}
              opacity={Math.sin(t * Math.PI)}
            />
          );
        })}
        {points.map((point, index) => {
          const breathe = 0.7 + 0.3 * Math.sin((frame / fps) * (0.6 + randoms[index] * 0.6) + index);
          return (
            <circle
              key={`node-${index}`}
              cx={point.x}
              cy={point.y}
              r={point.size}
              fill={index % 4 === 0 ? color("accent_primary") : color("accent_secondary")}
              opacity={breathe}
            />
          );
        })}
      </svg>
    </AbsoluteFill>
  );
};

export const FocusPulse: React.FC<{ children?: React.ReactNode }> = ({ children }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const pulse = 0.5 + 0.5 * Math.sin((frame / fps) * Math.PI);
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      <AbsoluteFill
        style={{
          background: `radial-gradient(circle at 50% 50%, ${color(
            "accent_primary",
          )}${Math.round(10 + pulse * 20).toString(16)} 0, transparent 45%)`,
        }}
      />
      {children}
    </AbsoluteFill>
  );
};
