import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { brand, color, fontStack, type ColorRole } from "../brand/tokens";
import { easing, entranceProgress, seededFloats } from "../lib/motion";

export type CharacterArchetype = "figure" | "shadow" | "outline";
export type CharacterStyle = "flat_cartoon" | "stickman";
export type CharacterPose = "standing" | "sitting" | "hunched";
export type CharacterAction =
  | "idle"
  | "walking"
  | "running"
  | "hesitating"
  | "reaching"
  | "turning"
  | "pointing"
  | "presenting"
  | "thinking"
  | "celebrating";

const DEG = Math.PI / 180;

function limb(
  x: number,
  y: number,
  length: number,
  angleDeg: number,
): [number, number] {
  const a = angleDeg * DEG;
  return [x + Math.sin(a) * length, y + Math.cos(a) * length];
}

function strokeStyle(archetype: CharacterArchetype, accent: string): string {
  if (archetype === "shadow") return "none";
  if (archetype === "outline") return color("text_secondary");
  return accent;
}

export const CharacterFigure: React.FC<{
  seed?: string;
  archetype?: CharacterArchetype;
  style?: CharacterStyle;
  pose?: CharacterPose;
  action?: CharacterAction;
  accentRole?: ColorRole;
  scale?: number;
}> = ({
  seed = "character",
  archetype = "figure",
  style = "flat_cartoon",
  pose = "standing",
  action = "idle",
  accentRole = "accent_primary",
  scale = 1,
}) => {
  const frame = useCurrentFrame();
  const { durationInFrames, fps } = useVideoConfig();
  const accent = color(accentRole);
  const stickman = style === "stickman";
  const fill =
    archetype === "shadow"
      ? color("background_ink")
      : archetype === "outline" || stickman
        ? "transparent"
        : color("background_charcoal");
  const inkStroke = stickman ? color("text_primary") : null;
  const stroke = stickman
    ? archetype === "shadow"
      ? strokeStyle(archetype, accent)
      : inkStroke!
    : strokeStyle(archetype, accent);
  const limbWidth = (base: number) => (stickman ? Math.max(4, base * 0.55) : base);
  const outlineWidth = stickman ? 3.2 : archetype === "outline" ? 3 : 1.6;
  const randoms = seededFloats(seed, 2);
  const phase = randoms[0] * Math.PI * 2;

  const entrance = entranceProgress(frame, fps);
  const progress = durationInFrames > 1 ? frame / (durationInFrames - 1) : 0;

  const breathe = Math.sin((frame / fps) * 1.6 + phase) * 2 * (action === "hesitating" ? 0.35 : 1);
  const stride = Math.sin((frame / fps) * 4.4 + phase);

  let bodyX = 0;
  let bodyY = 0;
  let bodyLean = 0;
  let legPhase = 0;
  let armPhase = 0;
  let flip = 1;

  if (action === "walking") {
    legPhase = stride;
    armPhase = -stride;
    bodyY = -Math.abs(stride) * 5;
  } else if (action === "running") {
    const sprint = Math.sin((frame / fps) * 8.2 + phase);
    legPhase = sprint;
    armPhase = -sprint * 1.15;
    bodyY = -Math.abs(sprint) * 7;
    bodyLean = 13;
  } else if (action === "celebrating") {
    bodyY = -Math.abs(Math.sin((frame / fps) * 5 + phase)) * 10;
  } else if (action === "thinking") {
    bodyX = Math.sin(progress * Math.PI * 2 + phase) * 4;
  } else if (action === "hesitating") {
    const wobble = Math.sin(progress * Math.PI * 2 + phase);
    bodyX = wobble * 26;
    legPhase = wobble * 0.5;
    armPhase = -wobble * 0.5;
  } else if (action === "turning") {
    const turn = Math.min(1, progress / 0.35);
    flip = 1 - turn * 0.55;
    bodyLean = turn * 8;
  }

  const sitting = pose === "sitting";
  const hunched = pose === "hunched";
  const hunch = hunched ? 1 : 0;
  const hipY = sitting ? 40 : 0;
  const torsoTilt = hunch ? 14 * DEG : bodyLean * DEG;

  const headY = -196 + (hunch ? 14 : 0) + breathe * 0.4 + bodyY + (action === "hesitating" ? 3 : 0);
  const shoulderY = -150 + (hunch ? 10 : 0) + breathe * 0.2 + bodyY - (action === "hesitating" ? 4 : 0);
  const hipCenterY = -20 + hipY + bodyY;

  const armAngle = (side: number) => 14 * side + armPhase * 22 * side;

  const reachAngle = action === "reaching" ? -118 * entrance : null;

  const legAngle = (side: number) => legPhase * 26 * side;
  const kneeBend = (side: number) =>
    sitting
      ? 86
      : Math.max(0, -legPhase * 18 * side) +
        (action === "walking" ? 12 : action === "running" ? 30 : 4);

  const upperArm = 58;
  const forearm = 52;
  const thigh = 68;
  const shin = 62;

  const armPoints = (side: number) => {
    const sx = 30 * side;
    const sy = shoulderY + 6;
    if (reachAngle !== null && side > 0) {
      const [ex, ey] = limb(sx, sy, upperArm, reachAngle * side);
      const [hx, hy] = limb(ex, ey, forearm, (reachAngle - 14) * side);
      return { sx, sy, ex, ey, hx, hy };
    }
    if (action === "pointing" && side > 0) {
      const a1 = -95 + Math.sin((frame / fps) * 2 + phase) * 3;
      const [ex, ey] = limb(sx, sy, upperArm, a1 * side);
      const [hx, hy] = limb(ex, ey, forearm, a1 * side);
      return { sx, sy, ex, ey, hx, hy };
    }
    if (action === "thinking" && side > 0) {
      const a1 = 40;
      const a2 = -140 + Math.sin((frame / fps) * 1.1 + phase) * 2;
      const [ex, ey] = limb(sx, sy, upperArm, a1 * side);
      const [hx, hy] = limb(ex, ey, forearm, a2 * side);
      return { sx, sy, ex, ey, hx, hy };
    }
    if (action === "celebrating" || action === "presenting") {
      const lift = action === "celebrating" ? 115 : 75;
      const base = action === "celebrating" ? 40 : 55;
      const a1 = (base + lift * entrance) * side;
      const [ex, ey] = limb(sx, sy, upperArm, a1);
      const [hx, hy] = limb(ex, ey, forearm, a1 + (action === "presenting" ? 20 : 15) * side);
      return { sx, sy, ex, ey, hx, hy };
    }
    const a1 = armAngle(side);
    const [ex, ey] = limb(sx, sy, upperArm, a1);
    const [hx, hy] = limb(ex, ey, forearm, a1 + 6 * side);
    return { sx, sy, ex, ey, hx, hy };
  };

  const legPoints = (side: number) => {
    const hx = 15 * side;
    const hy = hipCenterY;
    const a1 = legAngle(side);
    const [kx, ky] = limb(hx, hy, thigh, a1 + (sitting ? 78 * side : 2 * side));
    const [fx, fy] = limb(kx, ky, shin, a1 - kneeBend(side));
    return { hx, hy, kx, ky, fx, fy };
  };

  const leftArm = armPoints(-1);
  const rightArm = armPoints(1);
  const leftLeg = legPoints(-1);
  const rightLeg = legPoints(1);

  const torsoPath = `M ${-32 + hunch * 6} ${shoulderY}
    Q ${-36} ${(shoulderY + hipCenterY) / 2} ${-22} ${hipCenterY}
    L ${22} ${hipCenterY}
    Q ${36} ${(shoulderY + hipCenterY) / 2} ${32 - hunch * 6} ${shoulderY}
    Q 0 ${shoulderY - 12} ${-32 + hunch * 6} ${shoulderY} Z`;

  return (
    <svg
      width={340 * scale}
      height={420 * scale}
      viewBox="-170 -260 340 420"
      style={{
        transform: `translateX(${bodyX}px) scaleX(${flip})`,
        opacity: 0.4 + 0.6 * entrance,
        overflow: "visible",
      }}
    >
      <ellipse
        cx={0}
        cy={hipCenterY + thigh + shin + 6}
        rx={90}
        ry={12}
        fill={archetype === "shadow" ? accent : color("background_ink")}
        opacity={archetype === "shadow" ? 0.16 : 0.3}
      />
      <line
        x1={leftLeg.hx}
        y1={leftLeg.hy}
        x2={leftLeg.kx}
        y2={leftLeg.ky}
        stroke={fill === "transparent" ? stroke : fill}
        strokeWidth={limbWidth(16)}
        strokeLinecap="round"
      />
      <line
        x1={leftLeg.kx}
        y1={leftLeg.ky}
        x2={leftLeg.fx}
        y2={leftLeg.fy}
        stroke={fill === "transparent" ? stroke : fill}
        strokeWidth={limbWidth(13)}
        strokeLinecap="round"
      />
      <line
        x1={rightLeg.hx}
        y1={rightLeg.hy}
        x2={rightLeg.kx}
        y2={rightLeg.ky}
        stroke={fill === "transparent" ? stroke : fill}
        strokeWidth={limbWidth(16)}
        strokeLinecap="round"
      />
      <line
        x1={rightLeg.kx}
        y1={rightLeg.ky}
        x2={rightLeg.fx}
        y2={rightLeg.fy}
        stroke={fill === "transparent" ? stroke : fill}
        strokeWidth={limbWidth(13)}
        strokeLinecap="round"
      />
      <path
        d={torsoPath}
        fill={fill}
        stroke={stroke}
        strokeWidth={outlineWidth}
        transform={`rotate(${(torsoTilt * 180) / Math.PI} 0 ${hipCenterY})`}
      />
      <line
        x1={leftArm.sx}
        y1={leftArm.sy}
        x2={leftArm.ex}
        y2={leftArm.ey}
        stroke={fill === "transparent" ? stroke : fill}
        strokeWidth={limbWidth(12)}
        strokeLinecap="round"
      />
      <line
        x1={leftArm.ex}
        y1={leftArm.ey}
        x2={leftArm.hx}
        y2={leftArm.hy}
        stroke={fill === "transparent" ? stroke : fill}
        strokeWidth={limbWidth(10)}
        strokeLinecap="round"
      />
      <line
        x1={rightArm.sx}
        y1={rightArm.sy}
        x2={rightArm.ex}
        y2={rightArm.ey}
        stroke={fill === "transparent" ? stroke : fill}
        strokeWidth={limbWidth(12)}
        strokeLinecap="round"
      />
      <line
        x1={rightArm.ex}
        y1={rightArm.ey}
        x2={rightArm.hx}
        y2={rightArm.hy}
        stroke={fill === "transparent" ? stroke : fill}
        strokeWidth={limbWidth(10)}
        strokeLinecap="round"
      />
      <circle
        cx={hunch ? 16 : action === "thinking" ? 5 : 0}
        cy={headY}
        r={27}
        fill={fill}
        stroke={stroke}
        strokeWidth={outlineWidth}
      />
      {archetype === "figure" ? (
        <path
          d={`M ${-30 + hunch * 8} ${shoulderY + 4} Q 0 ${shoulderY - 14} ${
            30 - hunch * 8
          } ${shoulderY + 4}`}
          fill="none"
          stroke={accent}
          strokeWidth={2.4}
          opacity={0.85}
        />
      ) : null}
    </svg>
  );
};

export const SpeechBubble: React.FC<{
  text: string;
  accentRole?: ColorRole;
  delayFrames?: number;
  scale?: number;
}> = ({ text, accentRole = "accent_primary", delayFrames = 0, scale = 1 }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const accent = color(accentRole);
  const local = Math.max(0, frame - delayFrames);
  const pop = Math.min(1, local / (fps * 0.28));
  const eased = easing("entrance")(pop);
  const settle = Math.sin(pop * Math.PI) * 0.08;

  return (
    <div
      style={{
        position: "relative",
        transform: `scale(${(0.55 + 0.45 * eased + settle) * scale})`,
        transformOrigin: "bottom center",
        opacity: Math.min(1, pop * 2),
      }}
    >
      <div
        style={{
          background: color("surface_light"),
          color: color("text_on_light"),
          border: `3px solid ${accent}`,
          borderRadius: 26,
          padding: "20px 34px",
          fontFamily: fontStack(brand.typography.display),
          fontWeight: brand.typography.weights.heading,
          fontSize: brand.typography.scale.body,
          lineHeight: 1.25,
          textAlign: "center",
          maxWidth: 560,
        }}
      >
        {text}
      </div>
      <svg
        width={44}
        height={30}
        viewBox="0 0 44 30"
        style={{
          display: "block",
          margin: "-2px auto 0",
        }}
      >
        <path
          d="M 22 30 L 8 0 L 36 0 Z"
          fill={color("surface_light")}
          stroke={accent}
          strokeWidth={3}
          strokeLinejoin="round"
        />
        <rect x={10} y={0} width={24} height={4} fill={color("surface_light")} />
      </svg>
    </div>
  );
};

export const SceneProp: React.FC<{
  kind: "door" | "clock" | "mirror";
  seed?: string;
  accentRole?: ColorRole;
}> = ({ kind, seed = "prop", accentRole = "accent_primary" }) => {
  const frame = useCurrentFrame();
  const { durationInFrames, fps } = useVideoConfig();
  const accent = color(accentRole);
  const randoms = seededFloats(seed, 1);
  const side = randoms[0] > 0.5 ? 1 : -1;
  const progress = durationInFrames > 1 ? frame / (durationInFrames - 1) : 0;

  if (kind === "door") {
    const open = Math.min(1, progress / 0.5);
    return (
      <svg
        width={190}
        height={330}
        viewBox="0 0 190 330"
        style={{
          position: "absolute",
          bottom: 210,
          [side > 0 ? "right" : "left"]: 120,
          overflow: "visible",
        }}
      >
        <rect
          x={20}
          y={20}
          width={150}
          height={290}
          rx={6}
          fill={color("background_ink")}
          stroke={color("text_secondary")}
          strokeWidth={3}
        />
        <g style={{ transform: `perspective(600px) rotateY(${open * -38}deg)`, transformOrigin: "20px 165px" }}>
          <rect
            x={24}
            y={24}
            width={142}
            height={282}
            rx={4}
            fill={color("background_charcoal")}
            stroke={color("text_secondary")}
            strokeWidth={2}
          />
        </g>
        <rect x={12} y={20} width={6} height={290} fill={accent} opacity={0.15 + open * 0.75} />
      </svg>
    );
  }
  if (kind === "clock") {
    const minuteAngle = (frame / fps) * 24;
    const hourAngle = (frame / fps) * 2;
    return (
      <svg
        width={210}
        height={210}
        viewBox="0 0 210 210"
        style={{
          position: "absolute",
          top: 320,
          [side > 0 ? "right" : "left"]: 140,
          overflow: "visible",
        }}
      >
        <circle
          cx={105}
          cy={105}
          r={92}
          fill={color("background_ink")}
          stroke={color("text_secondary")}
          strokeWidth={4}
        />
        {Array.from({ length: 12 }).map((_, index) => {
          const angle = (index / 12) * Math.PI * 2;
          return (
            <line
              key={index}
              x1={105 + Math.sin(angle) * 78}
              y1={105 - Math.cos(angle) * 78}
              x2={105 + Math.sin(angle) * 86}
              y2={105 - Math.cos(angle) * 86}
              stroke={color("text_secondary")}
              strokeWidth={3}
            />
          );
        })}
        <line
          x1={105}
          y1={105}
          x2={105 + Math.sin(hourAngle * DEG) * 42}
          y2={105 - Math.cos(hourAngle * DEG) * 42}
          stroke={color("text_primary")}
          strokeWidth={7}
          strokeLinecap="round"
        />
        <line
          x1={105}
          y1={105}
          x2={105 + Math.sin(minuteAngle * DEG) * 66}
          y2={105 - Math.cos(minuteAngle * DEG) * 66}
          stroke={accent}
          strokeWidth={4}
          strokeLinecap="round"
        />
        <circle cx={105} cy={105} r={6} fill={accent} />
      </svg>
    );
  }
  const shimmer = Math.sin((frame / fps) * 1.2) * 0.08;
  return (
    <svg
      width={180}
      height={320}
      viewBox="0 0 180 320"
      style={{
        position: "absolute",
        bottom: 220,
        [side > 0 ? "right" : "left"]: 130,
        overflow: "visible",
      }}
    >
      <ellipse
        cx={90}
        cy={160}
        rx={62}
        ry={128}
        fill={color("background_ink")}
        stroke={color("text_secondary")}
        strokeWidth={4}
      />
      <ellipse
        cx={90}
        cy={160}
        rx={52}
        ry={116}
        fill="none"
        stroke={accent}
        strokeWidth={1.6}
        opacity={0.35 + shimmer}
      />
      <line
        x1={62}
        y1={86}
        x2={116}
        y2={230}
        stroke={color("text_primary")}
        strokeWidth={5}
        opacity={0.16 + shimmer}
      />
    </svg>
  );
};
