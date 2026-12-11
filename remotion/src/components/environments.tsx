import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { color } from "../brand/tokens";
import { entranceProgress, seededFloats } from "../lib/motion";

export type EnvironmentKind = "room" | "corridor" | "maze" | "abstract" | "memory";
export type EnvironmentMotion = "static" | "receding" | "expanding" | "looping";

function useEnvironmentClock(seed: string) {
  const frame = useCurrentFrame();
  const { durationInFrames, fps } = useVideoConfig();
  const t = durationInFrames > 1 ? frame / (durationInFrames - 1) : 0;
  const entrance = entranceProgress(frame, fps);
  return { frame, fps, t, entrance, randoms: seededFloats(seed, 10) };
}

const RoomEnvironment: React.FC<{
  seed: string;
  motion: EnvironmentMotion;
  intensity: number;
}> = ({ seed, motion, intensity }) => {
  const { t, randoms, entrance } = useEnvironmentClock(seed);
  const spread = motion === "expanding" ? 1 + t * 0.16 : 1;
  const shaftSway = Math.sin(t * Math.PI * 2) * 20;
  return (
    <AbsoluteFill>
      <div
        style={{
          position: "absolute",
          left: `${(12 + randoms[0] * 4) * spread}%`,
          right: `${(12 + randoms[1] * 4) * spread}%`,
          top: `${14 + randoms[2] * 4}%`,
          bottom: `${24 + randoms[3] * 4}%`,
          background: `linear-gradient(180deg, ${color("background_charcoal")} 0%, ${color("background_base")} 100%)`,
          border: `1px solid ${color("text_secondary")}22`,
          opacity: 0.7 + intensity * 0.3,
        }}
      />
      <div
        style={{
          position: "absolute",
          left: 0,
          right: 0,
          bottom: `${24 + randoms[3] * 4}%`,
          height: 2,
          background: color("text_secondary"),
          opacity: 0.25,
        }}
      />
      <svg
        width={240}
        height={200}
        viewBox="0 0 240 200"
        style={{
          position: "absolute",
          right: "10%",
          top: `${18 + randoms[4] * 4}%`,
          opacity: 0.9 * entrance,
        }}
      >
        <rect x={8} y={8} width={224} height={184} rx={10} fill={color("background_charcoal")} stroke={color("text_primary")} strokeWidth={6} />
        <rect x={22} y={22} width={196} height={156} rx={6} fill={color("support_blue")} opacity={0.55} />
        <circle cx={70} cy={64} r={22} fill={color("semantic_insight")} opacity={0.9} />
        <path d="M 22 150 L 90 96 L 150 150 Z" fill={color("surface_purple")} />
        <path d="M 120 150 L 178 108 L 218 150 Z" fill={color("accent_tertiary")} opacity={0.5} />
        <line x1={120} y1={22} x2={120} y2={178} stroke={color("background_charcoal")} strokeWidth={6} />
        <line x1={22} y1={100} x2={218} y2={100} stroke={color("background_charcoal")} strokeWidth={6} />
      </svg>
      <svg
        width={150}
        height={220}
        viewBox="0 0 150 220"
        style={{
          position: "absolute",
          left: "8%",
          bottom: `${24 + randoms[3] * 4}%`,
          opacity: 0.95 * entrance,
        }}
      >
        <circle cx={75} cy={70} r={38} fill={color("accent_secondary")} opacity={0.85} />
        <circle cx={48} cy={92} r={26} fill={color("accent_tertiary")} opacity={0.75} />
        <circle cx={102} cy={92} r={26} fill={color("support_cyan")} opacity={0.5} />
        <path d="M 48 130 L 102 130 L 92 200 L 58 200 Z" fill={color("semantic_tension")} opacity={0.85} />
      </svg>
      <svg
        width={130}
        height={100}
        viewBox="0 0 130 100"
        style={{
          position: "absolute",
          left: "38%",
          top: `${20 + randoms[2] * 5}%`,
          opacity: 0.85 * entrance,
        }}
      >
        <rect x={6} y={6} width={118} height={88} rx={8} fill={color("background_charcoal")} stroke={color("text_primary")} strokeWidth={5} />
        <path d="M 24 74 Q 65 24 106 74 Z" fill={color("accent_primary")} opacity={0.8} />
      </svg>
      <div
        style={{
          position: "absolute",
          left: `${58 + shaftSway * 0.1}%`,
          top: `${10 + randoms[4] * 6}%`,
          width: `${16 + intensity * 10}%`,
          height: "70%",
          background: `linear-gradient(200deg, ${color("surface_purple")}33 0%, transparent 70%)`,
          transform: `skewX(-14deg) translateX(${shaftSway}px)`,
          opacity: entrance,
        }}
      />
      {Array.from({ length: 5 }).map((_, index) => {
        const drift = ((t * (0.2 + randoms[5 + index] * 0.3)) % 1);
        return (
          <div
            key={index}
            style={{
              position: "absolute",
              left: `${10 + randoms[5 + index] * 80}%`,
              top: `${90 - drift * 80}%`,
              width: 5,
              height: 5,
              borderRadius: 3,
              background: color("text_primary"),
              opacity: 0.14 * (1 - drift) * (0.5 + intensity),
            }}
          />
        );
      })}
    </AbsoluteFill>
  );
};

const CorridorEnvironment: React.FC<{
  seed: string;
  motion: EnvironmentMotion;
  intensity: number;
}> = ({ seed, motion, intensity }) => {
  const { t, randoms, entrance } = useEnvironmentClock(seed);
  const speed = motion === "static" ? 0 : 0.16 + intensity * 0.14;
  const rawOffset = motion === "looping" ? (t * 2.2) % 1 : t * 2.2;
  const offset = motion === "static" ? 0 : rawOffset;
  const vanishingY = 42;
  const depths = [0, 1, 2, 3, 4, 5];
  return (
    <AbsoluteFill>
      <div
        style={{
          position: "absolute",
          left: 0,
          right: 0,
          top: 0,
          bottom: 0,
          background: `radial-gradient(ellipse at 50% ${vanishingY}%, ${color("surface_purple")}30 0%, transparent 55%)`,
          opacity: 0.5 + intensity * 0.5,
        }}
      />
      {depths.map((depth) => {
        const phase = (depth - offset + 1) % depths.length;
        const scale = Math.pow(0.58, phase);
        const opacity = entrance * Math.max(0, 1 - phase / (depths.length - 0.2));
        const width = 78 * scale;
        const height = 62 * scale;
        return (
          <div
            key={depth}
            style={{
              position: "absolute",
              left: `${50 - width / 2}%`,
              top: `${vanishingY + (100 - vanishingY) * (1 - scale) * 0.92 - height / 2}%`,
              width: `${width}%`,
              height: `${height}%`,
              border: `3px solid ${color("text_secondary")}`,
              opacity: opacity * (0.34 + intensity * 0.4),
              borderRadius: 4,
              boxShadow: phase < 0.6 ? `0 0 ${40 * scale}px ${color("accent_primary")}30` : "none",
            }}
          />
        );
      })}
      {[0, 1, 2, 3].map((index) => {
        const x = (randoms[index] - 0.5) * 130;
        return (
          <div
            key={`line-${index}`}
            style={{
              position: "absolute",
              left: "50%",
              top: `${vanishingY}%`,
              width: 2,
              height: "60%",
              background: color("text_secondary"),
              opacity: 0.12,
              transformOrigin: "top center",
              transform: `translateX(${x}px) rotate(${x * 0.28}deg)`,
            }}
          />
        );
      })}
    </AbsoluteFill>
  );
};

const MazeEnvironment: React.FC<{
  seed: string;
  motion: EnvironmentMotion;
  intensity: number;
}> = ({ seed, motion, intensity }) => {
  const { t, randoms, entrance } = useEnvironmentClock(seed);
  const rings = 4;
  const growth = motion === "expanding" ? t * 26 : motion === "receding" ? -t * 18 : 0;
  const rotation = motion === "looping" ? t * 40 : randoms[0] * 6 - 3;
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      {Array.from({ length: rings }).map((_, ring) => {
        const size = 30 + ring * 17 + growth * (ring / rings);
        const gapCount = 2 + (ring % 2);
        const gaps = Array.from({ length: gapCount }).map((_, gap) => {
          const start = randoms[ring * 3 + gap] * 360;
          return { start, span: 26 + randoms[ring + 4] * 22 };
        });
        return (
          <div
            key={ring}
            style={{
              position: "absolute",
              width: `${size}%`,
              height: `${size * 1.24}%`,
              borderRadius: 10,
              border: `${4 + ring}px solid ${color(ring % 2 === 0 ? "text_secondary" : "accent_primary")}`,
              opacity: (entrance * (0.16 + intensity * 0.3)) * (1 - ring * 0.14),
              clipPath: `polygon(0% 0%, 100% 0%, 100% 100%, 0% 100%)`,
              transform: `rotate(${rotation + ring * 3}deg)`,
              maskImage: `conic-gradient(from ${gaps[0].start}deg, transparent 0deg ${gaps[0].span}deg, black ${gaps[0].span}deg 360deg)`,
              WebkitMaskImage: `conic-gradient(from ${gaps[0].start}deg, transparent 0deg ${gaps[0].span}deg, black ${gaps[0].span}deg 360deg)`,
            }}
          />
        );
      })}
    </AbsoluteFill>
  );
};

const MemoryEnvironment: React.FC<{
  seed: string;
  motion: EnvironmentMotion;
  intensity: number;
}> = ({ seed, motion, intensity }) => {
  const { t, randoms, entrance } = useEnvironmentClock(seed);
  const fragments = 7;
  return (
    <AbsoluteFill>
      {Array.from({ length: fragments }).map((_, index) => {
        const depth = 0.3 + (index / fragments) * 0.7;
        const rise = motion === "receding" ? t * 60 * depth : t * 26 * depth;
        const x = 8 + randoms[index] * 74;
        const y = 78 - ((randoms[index + 5] * 60 + rise) % 74);
        const size = 90 + randoms[index + 2] * 130 * depth;
        return (
          <div
            key={index}
            style={{
              position: "absolute",
              left: `${x}%`,
              top: `${y}%`,
              width: size,
              height: size * 0.72,
              borderRadius: 12,
              border: `1.5px solid ${color("support_cyan")}`,
              background: `${color("background_charcoal")}66`,
              opacity: entrance * (0.10 + intensity * 0.22) * depth,
              transform: `translateY(${-rise * 0.4}px)`,
            }}
          />
        );
      })}
    </AbsoluteFill>
  );
};

const AbstractEnvironment: React.FC<{
  seed: string;
  motion: EnvironmentMotion;
  intensity: number;
}> = ({ seed, motion, intensity }) => {
  const { t, entrance } = useEnvironmentClock(seed);
  const scale = motion === "expanding" ? 1 + t * 0.2 : 1;
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      <div
        style={{
          position: "absolute",
          width: `${46 * scale}%`,
          height: `${46 * scale}%`,
          borderRadius: "50%",
          border: `2px solid ${color("accent_primary")}`,
          opacity: entrance * (0.2 + intensity * 0.3),
          boxShadow: `0 0 90px ${color("accent_primary")}22`,
        }}
      />
      <div
        style={{
          position: "absolute",
          width: `${64 * scale}%`,
          height: `${64 * scale}%`,
          borderRadius: "50%",
          border: `1px solid ${color("support_cyan")}`,
          opacity: entrance * 0.16,
          transform: `rotate(${t * 30}deg) scaleY(0.36)`,
        }}
      />
    </AbsoluteFill>
  );
};

export const EnvironmentView: React.FC<{
  kind: EnvironmentKind;
  motion?: EnvironmentMotion;
  intensity?: number;
  seed?: string;
}> = ({ kind, motion = "static", intensity = 0.5, seed = "environment" }) => {
  if (kind === "room") {
    return <RoomEnvironment seed={seed} motion={motion} intensity={intensity} />;
  }
  if (kind === "corridor") {
    return <CorridorEnvironment seed={seed} motion={motion} intensity={intensity} />;
  }
  if (kind === "maze") {
    return <MazeEnvironment seed={seed} motion={motion} intensity={intensity} />;
  }
  if (kind === "memory") {
    return <MemoryEnvironment seed={seed} motion={motion} intensity={intensity} />;
  }
  return <AbstractEnvironment seed={seed} motion={motion} intensity={intensity} />;
};
