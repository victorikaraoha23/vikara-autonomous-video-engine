import React from "react";
import { useCurrentFrame, useVideoConfig } from "remotion";
import { color, type ColorRole } from "../brand/tokens";
import { entranceProgress, seededFloats } from "../lib/motion";

export type CharacterArchetype = "figure" | "shadow" | "outline";
export type CharacterPose = "standing" | "sitting" | "hunched";
export type CharacterAction =
  | "idle"
  | "walking"
  | "hesitating"
  | "reaching"
  | "turning";

const DEG = Math.PI / 180;

const SKIN_TONES = ["#f2c29b", "#d9a06b", "#8d5a3b", "#f7d3b0"];
const HAIR_COLORS = ["#2f2a3d", "#6b4226", "#c98a3d", "#141420"];

function limb(
  x: number,
  y: number,
  length: number,
  angleDeg: number,
): [number, number] {
  const a = angleDeg * DEG;
  return [x + Math.sin(a) * length, y + Math.cos(a) * length];
}

export const CharacterFigure: React.FC<{
  seed?: string;
  archetype?: CharacterArchetype;
  pose?: CharacterPose;
  action?: CharacterAction;
  accentRole?: ColorRole;
  scale?: number;
}> = ({
  seed = "character",
  archetype = "figure",
  pose = "standing",
  action = "idle",
  accentRole = "accent_primary",
  scale = 1,
}) => {
  const frame = useCurrentFrame();
  const { durationInFrames, fps } = useVideoConfig();
  const accent = color(accentRole);
  const ink = color("text_primary");
  const muted = color("text_secondary");
  const randoms = seededFloats(seed, 4);
  const phase = randoms[0] * Math.PI * 2;
  const skin = SKIN_TONES[Math.floor(randoms[1] * SKIN_TONES.length) % SKIN_TONES.length];
  const hairColor = HAIR_COLORS[Math.floor(randoms[2] * HAIR_COLORS.length) % HAIR_COLORS.length];
  const hairStyle = Math.floor(randoms[3] * 3) % 3;

  const fill =
    archetype === "shadow"
      ? color("background_ink")
      : archetype === "outline"
        ? "transparent"
        : accent;
  const skinFill = archetype === "shadow" ? fill : archetype === "outline" ? "transparent" : skin;
  const hairFill = archetype === "shadow" ? fill : archetype === "outline" ? "transparent" : hairColor;
  const outlineColor = archetype === "outline" ? muted : archetype === "shadow" ? "none" : ink;
  const outlineWidth = archetype === "outline" ? 3 : 5;

  const entrance = entranceProgress(frame, fps);
  const progress = durationInFrames > 1 ? frame / (durationInFrames - 1) : 0;

  const breathe = Math.sin((frame / fps) * 1.6 + phase) * 2 * (action === "hesitating" ? 0.35 : 1);
  const stride = Math.sin((frame / fps) * 4.4 + phase);
  const blink = frame % 96 < 4;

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
      : Math.max(0, -legPhase * 18 * side) + (action === "walking" ? 12 : 4);

  const upperArm = 58;
  const forearm = 52;
  const thigh = 68;
  const shin = 62;

  const armPoints = (side: number) => {
    const sx = 34 * side;
    const sy = shoulderY + 6;
    if (reachAngle !== null && side > 0) {
      const [ex, ey] = limb(sx, sy, upperArm, reachAngle * side);
      const [hx, hy] = limb(ex, ey, forearm, (reachAngle - 14) * side);
      return { sx, sy, ex, ey, hx, hy };
    }
    const a1 = armAngle(side);
    const [ex, ey] = limb(sx, sy, upperArm, a1);
    const [hx, hy] = limb(ex, ey, forearm, a1 + 6 * side);
    return { sx, sy, ex, ey, hx, hy };
  };

  const legPoints = (side: number) => {
    const hx = 17 * side;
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

  const torsoPath = `M ${-40 + hunch * 8} ${shoulderY}
    Q ${-46} ${(shoulderY + hipCenterY) / 2} ${-30} ${hipCenterY}
    L ${30} ${hipCenterY}
    Q ${46} ${(shoulderY + hipCenterY) / 2} ${40 - hunch * 8} ${shoulderY}
    Q 0 ${shoulderY - 16} ${-40 + hunch * 8} ${shoulderY} Z`;

  const outlinedSegment = (
    key: string,
    x1: number,
    y1: number,
    x2: number,
    y2: number,
    segmentColor: string,
    width: number,
  ) => (
    <g key={key}>
      {archetype !== "shadow" && archetype !== "outline" ? (
        <line
          x1={x1} y1={y1} x2={x2} y2={y2}
          stroke={ink}
          strokeWidth={width + 5}
          strokeLinecap="round"
        />
      ) : null}
      <line
        x1={x1} y1={y1} x2={x2} y2={y2}
        stroke={archetype === "outline" ? muted : archetype === "shadow" ? fill : segmentColor}
        strokeWidth={archetype === "shadow" ? width + 5 : width}
        strokeLinecap="round"
      />
    </g>
  );

  const face = () => {
    if (archetype === "shadow") return null;
    const eyeRy = blink ? 1.6 : 7;
    const browTilt = action === "hesitating" ? -7 : 2;
    return (
      <g>
        <ellipse cx={-15} cy={headY + 2} rx={5.5} ry={eyeRy} fill={archetype === "outline" ? muted : ink} />
        <ellipse cx={15} cy={headY + 2} rx={5.5} ry={eyeRy} fill={archetype === "outline" ? muted : ink} />
        <path
          d={`M ${-25} ${headY - 16} q 10 ${browTilt} 19 ${-browTilt}`}
          stroke={archetype === "outline" ? muted : ink}
          strokeWidth={4}
          strokeLinecap="round"
          fill="none"
        />
        <path
          d={`M 25 ${headY - 16} q -10 ${browTilt} -19 ${-browTilt}`}
          stroke={archetype === "outline" ? muted : ink}
          strokeWidth={4}
          strokeLinecap="round"
          fill="none"
        />
        {action === "reaching" ? (
          <ellipse cx={0} cy={headY + 24} rx={9} ry={11} fill={archetype === "outline" ? "none" : ink} stroke={archetype === "outline" ? muted : "none"} strokeWidth={3} />
        ) : action === "hesitating" ? (
          <path
            d={`M ${-12} ${headY + 26} q 6 5 12 0 q 6 -5 12 0`}
            stroke={archetype === "outline" ? muted : ink}
            strokeWidth={3.5}
            strokeLinecap="round"
            fill="none"
          />
        ) : (
          <path
            d={`M ${-14} ${headY + 20} q 14 ${action === "walking" ? 12 : 9} 28 0`}
            stroke={archetype === "outline" ? muted : ink}
            strokeWidth={3.5}
            strokeLinecap="round"
            fill="none"
          />
        )}
        {archetype === "figure" ? (
          <g opacity={0.18}>
            <circle cx={-27} cy={headY + 14} r={7} fill={accent} />
            <circle cx={27} cy={headY + 14} r={7} fill={accent} />
          </g>
        ) : null}
      </g>
    );
  };

  const hair = () => {
    if (archetype === "shadow") return null;
    const cap = `M ${-44} ${headY - 8} Q ${-50} ${headY - 56} 0 ${headY - 52} Q ${50} ${headY - 56} ${44} ${headY - 8}`;
    const fringe =
      hairStyle === 0
        ? ` Q 20 ${headY - 26} ${-44} ${headY - 8}`
        : hairStyle === 1
          ? ` Q 30 ${headY - 34} 12 ${headY - 18} Q 0 ${headY - 32} ${-14} ${headY - 18} Q ${-28} ${headY - 30} ${-44} ${headY - 8}`
          : ` Q 24 ${headY - 22} 0 ${headY - 24} Q ${-24} ${headY - 26} ${-44} ${headY - 8}`;
    return (
      <path
        d={`${cap}${fringe} Z`}
        fill={hairFill}
        stroke={outlineColor === "none" ? undefined : outlineColor}
        strokeWidth={outlineWidth - 1}
      />
    );
  };

  const hand = (cx: number, cy: number) =>
    archetype === "shadow" ? null : (
      <circle
        cx={cx}
        cy={cy}
        r={9}
        fill={skinFill}
        stroke={outlineColor === "none" ? undefined : outlineColor}
        strokeWidth={4}
      />
    );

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
        opacity={archetype === "shadow" ? 0.16 : 0.22}
      />
      {outlinedSegment("ll1", leftLeg.hx, leftLeg.hy, leftLeg.kx, leftLeg.ky, color("background_ink"), 13)}
      {outlinedSegment("ll2", leftLeg.kx, leftLeg.ky, leftLeg.fx, leftLeg.fy, color("background_ink"), 11)}
      <ellipse cx={leftLeg.fx} cy={leftLeg.fy + 4} rx={15} ry={7} fill={archetype === "outline" ? "none" : fill === "transparent" ? color("background_ink") : color("background_ink")} stroke={outlineColor === "none" ? undefined : outlineColor} strokeWidth={outlineWidth - 2} />
      {outlinedSegment("rl1", rightLeg.hx, rightLeg.hy, rightLeg.kx, rightLeg.ky, color("background_ink"), 13)}
      {outlinedSegment("rl2", rightLeg.kx, rightLeg.ky, rightLeg.fx, rightLeg.fy, color("background_ink"), 11)}
      <ellipse cx={rightLeg.fx} cy={rightLeg.fy + 4} rx={15} ry={7} fill={archetype === "outline" ? "none" : color("background_ink")} stroke={outlineColor === "none" ? undefined : outlineColor} strokeWidth={outlineWidth - 2} />
      <path
        d={torsoPath}
        fill={fill}
        stroke={outlineColor === "none" ? undefined : outlineColor}
        strokeWidth={outlineWidth}
        transform={`rotate(${(torsoTilt * 180) / Math.PI} 0 ${hipCenterY})`}
      />
      {outlinedSegment("la1", leftArm.sx, leftArm.sy, leftArm.ex, leftArm.ey, fill === "transparent" ? muted : fill, 11)}
      {outlinedSegment("la2", leftArm.ex, leftArm.ey, leftArm.hx, leftArm.hy, skinFill === "transparent" ? muted : skinFill, 9)}
      {hand(leftArm.hx, leftArm.hy)}
      {outlinedSegment("ra1", rightArm.sx, rightArm.sy, rightArm.ex, rightArm.ey, fill === "transparent" ? muted : fill, 11)}
      {outlinedSegment("ra2", rightArm.ex, rightArm.ey, rightArm.hx, rightArm.hy, skinFill === "transparent" ? muted : skinFill, 9)}
      {hand(rightArm.hx, rightArm.hy)}
      <circle
        cx={hunch ? 16 : 0}
        cy={headY}
        r={44}
        fill={skinFill}
        stroke={outlineColor === "none" ? undefined : outlineColor}
        strokeWidth={outlineWidth}
      />
      {hair()}
      {face()}
    </svg>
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
          stroke={color("text_primary")}
          strokeWidth={4}
        />
        <g style={{ transform: `perspective(600px) rotateY(${open * -38}deg)`, transformOrigin: "20px 165px" }}>
          <rect
            x={24}
            y={24}
            width={142}
            height={282}
            rx={4}
            fill={color("surface_purple")}
            stroke={color("text_primary")}
            strokeWidth={3}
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
          fill={color("background_charcoal")}
          stroke={color("text_primary")}
          strokeWidth={5}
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
        fill={color("background_charcoal")}
        stroke={color("text_primary")}
        strokeWidth={5}
      />
      <ellipse
        cx={90}
        cy={160}
        rx={52}
        ry={116}
        fill="none"
        stroke={accent}
        strokeWidth={2}
        opacity={0.45 + shimmer}
      />
      <line
        x1={62}
        y1={86}
        x2={116}
        y2={230}
        stroke={color("text_secondary")}
        strokeWidth={5}
        opacity={0.35 + shimmer}
      />
    </svg>
  );
};
