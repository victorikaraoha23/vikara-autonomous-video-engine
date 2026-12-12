import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { brand, color, fontStack, type ColorRole } from "../brand/tokens";
import { easing, entranceProgress, seededFloats } from "../lib/motion";
import { createGaitSolver } from "./ink-motion";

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

export type CharacterPropInteraction = {
  prop: "phone";
  hand: "right";
  grasp_at: number;
  release_at: number;
  transition_seconds?: number;
};

const DEG = Math.PI / 180;

export type Pt = { x: number; y: number };

export function limb(
  x: number,
  y: number,
  length: number,
  angleDeg: number,
): [number, number] {
  const a = angleDeg * DEG;
  return [x + Math.sin(a) * length, y + Math.cos(a) * length];
}

export function rotate(p: Pt, deg: number): Pt {
  const a = deg * DEG;
  return {
    x: p.x * Math.cos(a) - p.y * Math.sin(a),
    y: p.x * Math.sin(a) + p.y * Math.cos(a),
  };
}

export function ctrl(a: Pt, joint: Pt, b: Pt): Pt {
  const mx = (a.x + b.x) / 2;
  const my = (a.y + b.y) / 2;
  return { x: mx + (joint.x - mx) * 0.8, y: my + (joint.y - my) * 0.8 };
}

function r2(n: number): number {
  return Math.round(n * 100) / 100;
}

export function quadPath(a: Pt, joint: Pt, b: Pt): string {
  const c = ctrl(a, joint, b);
  return `M ${r2(a.x)} ${r2(a.y)} Q ${r2(c.x)} ${r2(c.y)} ${r2(b.x)} ${r2(b.y)}`;
}

export function springPop(t: number): number {
  const x = Math.max(0, Math.min(1.15, t));
  if (x >= 1.15) return 1;
  return 1 - Math.exp(-5.2 * x) * Math.cos(9.5 * x);
}

function strokeStyle(archetype: CharacterArchetype, accent: string): string {
  if (archetype === "shadow") return "none";
  if (archetype === "outline") return color("text_secondary");
  return accent;
}

export type StickSkeleton = {
  groundY: number;
  hip: Pt;
  neck: Pt;
  spineCtrl: Pt;
  headC: Pt;
  headR: number;
  armRoot: Pt;
  legRoot: Pt;
  arms: { side: number; s: Pt; e: Pt; h: Pt }[];
  legs: { side: number; h: Pt; k: Pt; f: Pt }[];
};

const UPPER_ARM = 58;
const FOREARM = 52;
const THIGH = 68;
const SHIN = 62;
const HEAD_R = 27;
export const STICK_GROUND = 116;

// Ink Motion locomotion profiles retain the existing character rig proportions.
const WALK_INK_GAIT = createGaitSolver({ kind: "walk", thigh: THIGH, shin: SHIN, ground: STICK_GROUND, ankleY: STICK_GROUND });
const RUN_INK_GAIT = createGaitSolver({ kind: "run", thigh: THIGH, shin: SHIN, ground: STICK_GROUND, ankleY: STICK_GROUND });

export type StickOptions = {
  action: CharacterAction;
  pose: CharacterPose;
  frame: number;
  fps: number;
  phase: number;
  progress: number;
  entrance: number;
  durationInFrames?: number;
  suppressArm?: number;
  armAngles?: Partial<Record<"1" | "-1", { a1: number; a2: number }>>;
};

export function stickSkeleton(opts: StickOptions): StickSkeleton {
  const { action, pose, frame, fps, phase, progress, entrance } = opts;
  const sitting = pose === "sitting";
  const hunched = pose === "hunched";
  const hunch = hunched ? 1 : 0;

  const breathe =
    Math.sin((frame / fps) * 1.6 + phase) * 2 * (action === "hesitating" ? 0.35 : 1);
  const gaitPeriod = action === "running" ? RUN_INK_GAIT.period : WALK_INK_GAIT.period;
  const stride = Math.sin((frame / fps) * (Math.PI * 2 / gaitPeriod) + phase);

  let bodyX = 0;
  let bodyY = 0;
  let bodyLean = 0;
  let legPhase = 0;
  let armPhase = 0;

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
    bodyLean = Math.min(1, progress / 0.35) * 8;
  }

  const hipY = sitting ? 40 : 0;
  const tilt = hunch ? 14 : bodyLean;
  const hip: Pt = { x: bodyX, y: -20 + hipY + bodyY };
  const shoulderY = -150 + (hunch ? 10 : 0) + breathe * 0.2 + bodyY - (action === "hesitating" ? 4 : 0);

  const neck = {
    x: hip.x + rotate({ x: 0, y: shoulderY - 6 - hip.y }, tilt).x,
    y: hip.y + rotate({ x: 0, y: shoulderY - 6 - hip.y }, tilt).y,
  };
  const armRoot = {
    x: hip.x + rotate({ x: 0, y: shoulderY + 6 - hip.y }, tilt).x,
    y: hip.y + rotate({ x: 0, y: shoulderY + 6 - hip.y }, tilt).y,
  };
  const legRoot: Pt = { x: hip.x, y: hip.y };

  const spineMid = { x: (hip.x + neck.x) / 2 + Math.sin(tilt * DEG) * 10, y: (hip.y + neck.y) / 2 + 4 };

  const headTilt =
    tilt + (action === "thinking" ? 12 : 0) + Math.sin((frame / fps) * 1.3 + phase) * 2;
  const headOffset = rotate({ x: 0, y: -33 }, headTilt);
  const headC: Pt = { x: neck.x + headOffset.x, y: neck.y + headOffset.y };

  const armAngle = (side: number) => 14 * side + armPhase * 22 * side;
  const reachAngle = action === "reaching" ? -118 * entrance : null;

  const armAngles = (side: number): [number, number] => {
    const override = opts.armAngles?.[String(side) as "1" | "-1"];
    if (override) return [override.a1, override.a2];
    if (reachAngle !== null && side > 0) return [reachAngle, reachAngle - 14];
    if (action === "pointing" && side > 0) {
      const a1 = -95 + Math.sin((frame / fps) * 2 + phase) * 3;
      return [a1, a1];
    }
    if (action === "thinking" && side > 0) {
      return [40, -140 + Math.sin((frame / fps) * 1.1 + phase) * 2];
    }
    if (action === "celebrating" || action === "presenting") {
      const lift = action === "celebrating" ? 115 : 75;
      const base = action === "celebrating" ? 40 : 55;
      const a1 = (base + lift * entrance) * side;
      return [a1, a1 + (action === "presenting" ? 20 : 15) * side];
    }
    return [armAngle(side), armAngle(side) + 6 * side];
  };

  const kneeBend = (side: number) =>
    sitting
      ? 86
      : Math.max(0, -legPhase * 18 * side) +
        (action === "walking" ? 12 : action === "running" ? 30 : 4);

  const arms = ([-1, 1] as const)
    .filter((side) => opts.suppressArm !== side)
    .map((side) => {
      const [a1, a2] = armAngles(side);
      const [ex, ey] = limb(armRoot.x, armRoot.y, UPPER_ARM, a1);
      const [hx, hy] = limb(ex, ey, FOREARM, a2);
      return { side, s: armRoot, e: { x: ex, y: ey }, h: { x: hx, y: hy } };
    });

  const legs = ([-1, 1] as const).map((side) => {
    const a1 = legPhase * 26 * side + (sitting ? 78 * side : 2 * side);
    const [kx, ky] = limb(legRoot.x, legRoot.y, THIGH, a1);
    const [fx, fy] = limb(kx, ky, SHIN, a1 - kneeBend(side));
    return { side, h: legRoot, k: { x: kx, y: ky }, f: { x: fx, y: fy } };
  });

  const skeleton: StickSkeleton = {
    groundY: STICK_GROUND,
    hip,
    neck,
    spineCtrl: spineMid,
    headC,
    headR: HEAD_R,
    armRoot,
    legRoot,
    arms,
    legs,
  };

  if (action === "walking" || action === "running") {
    const gait = action === "running" ? RUN_INK_GAIT : WALK_INK_GAIT;
    const gaitPose = gait.pose((frame / fps) / gait.period + phase / (Math.PI * 2));
    const mapGaitPoint = (point: readonly [number, number]): Pt => ({
      x: bodyX + (point[0] - 40),
      y: STICK_GROUND + (point[1] - STICK_GROUND),
    });
    const gaitHip = mapGaitPoint(gaitPose.hip);
    const torsoShiftY = gaitHip.y - skeleton.hip.y;

    skeleton.hip = gaitHip;
    skeleton.legRoot = gaitHip;
    skeleton.neck = { ...skeleton.neck, y: skeleton.neck.y + torsoShiftY };
    skeleton.spineCtrl = { ...skeleton.spineCtrl, y: skeleton.spineCtrl.y + torsoShiftY };
    skeleton.headC = { ...skeleton.headC, y: skeleton.headC.y + torsoShiftY };
    skeleton.armRoot = { ...skeleton.armRoot, y: skeleton.armRoot.y + torsoShiftY };
    skeleton.arms = skeleton.arms.map((arm) => ({
      ...arm,
      s: { ...arm.s, y: arm.s.y + torsoShiftY },
      e: { ...arm.e, y: arm.e.y + torsoShiftY },
      h: { ...arm.h, y: arm.h.y + torsoShiftY },
    }));
    skeleton.legs = gaitPose.feet.map((foot, index) => ({
      side: index === 0 ? -1 : 1,
      h: gaitHip,
      k: mapGaitPoint(foot.knee),
      f: mapGaitPoint(foot.ankle),
    }));
  }

  return skeleton;
}

export type CharacterActionCue = {
  at: number;
  action: CharacterAction;
  pose?: CharacterPose | null;
  transition_seconds?: number;
};

function blendPoint(a: Pt, b: Pt, t: number): Pt {
  return { x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t };
}

export function blendStickSkeleton(a: StickSkeleton, b: StickSkeleton, t: number): StickSkeleton {
  const mix = Math.max(0, Math.min(1, t));
  return {
    groundY: a.groundY + (b.groundY - a.groundY) * mix,
    hip: blendPoint(a.hip, b.hip, mix),
    neck: blendPoint(a.neck, b.neck, mix),
    spineCtrl: blendPoint(a.spineCtrl, b.spineCtrl, mix),
    headC: blendPoint(a.headC, b.headC, mix),
    headR: a.headR + (b.headR - a.headR) * mix,
    armRoot: blendPoint(a.armRoot, b.armRoot, mix),
    legRoot: blendPoint(a.legRoot, b.legRoot, mix),
    arms: b.arms.map((arm, index) => ({
      side: arm.side,
      s: blendPoint(a.arms[index]?.s ?? arm.s, arm.s, mix),
      e: blendPoint(a.arms[index]?.e ?? arm.e, arm.e, mix),
      h: blendPoint(a.arms[index]?.h ?? arm.h, arm.h, mix),
    })),
    legs: b.legs.map((leg, index) => ({
      side: leg.side,
      h: blendPoint(a.legs[index]?.h ?? leg.h, leg.h, mix),
      k: blendPoint(a.legs[index]?.k ?? leg.k, leg.k, mix),
      f: blendPoint(a.legs[index]?.f ?? leg.f, leg.f, mix),
    })),
  };
}

export function stickSkeletonWithTrack(
  opts: StickOptions,
  track: CharacterActionCue[] = [],
): StickSkeleton {
  if (track.length === 0) return stickSkeleton(opts);
  const progress = Math.max(0, Math.min(1, opts.progress));
  let activeIndex = -1;
  for (let index = 0; index < track.length; index += 1) {
    if (track[index].at <= progress) activeIndex = index;
    else break;
  }
  if (activeIndex < 0) return stickSkeleton(opts);

  const active = track[activeIndex];
  const previous = activeIndex > 0
    ? track[activeIndex - 1]
    : { at: 0, action: opts.action, pose: opts.pose };
  const totalFrames = opts.durationInFrames ?? Math.max(1, Math.round(opts.frame / Math.max(progress, 0.001)));
  const activeFrame = active.at * Math.max(0, totalFrames - 1);
  const transitionFrames = Math.max(0, (active.transition_seconds ?? 0.18) * opts.fps);
  const nextSkeleton = stickSkeleton({
    ...opts,
    action: active.action,
    pose: active.pose ?? opts.pose,
  });
  if (transitionFrames === 0) return nextSkeleton;

  const transitionProgress = (opts.frame - activeFrame) / transitionFrames;
  if (transitionProgress >= 1) return nextSkeleton;
  const previousSkeleton = stickSkeleton({
    ...opts,
    action: previous.action,
    pose: previous.pose ?? opts.pose,
  });
  const eased = transitionProgress * transitionProgress * (3 - 2 * transitionProgress);
  return blendStickSkeleton(previousSkeleton, nextSkeleton, eased);
}

export function toWorld(s: StickSkeleton, xC: number, groundY: number, scale: number): StickSkeleton {
  const map = (p: Pt): Pt => ({ x: xC + p.x * scale, y: groundY + (p.y - STICK_GROUND) * scale });
  return {
    groundY,
    hip: map(s.hip),
    neck: map(s.neck),
    spineCtrl: map(s.spineCtrl),
    headC: map(s.headC),
    headR: s.headR * scale,
    armRoot: map(s.armRoot),
    legRoot: map(s.legRoot),
    arms: s.arms.map((a) => ({ side: a.side, s: map(a.s), e: map(a.e), h: map(a.h) })),
    legs: s.legs.map((l) => ({ side: l.side, h: map(l.h), k: map(l.k), f: map(l.f) })),
  };
}

export function resolvePhoneAnchor(
  skeleton: StickSkeleton,
  interaction: CharacterPropInteraction,
  progress: number,
  fps: number,
  durationInFrames: number,
): Pt {
  const hand = skeleton.arms.find((arm) => arm.side === 1)?.h ?? skeleton.armRoot;
  const rest: Pt = { x: -118, y: -102 };
  const transition = Math.max(
    0.001,
    (interaction.transition_seconds ?? 0.24) * fps / Math.max(1, durationInFrames - 1),
  );
  const smooth = (value: number) => {
    const t = Math.max(0, Math.min(1, value));
    return t * t * (3 - 2 * t);
  };
  if (progress < interaction.grasp_at) return rest;
  if (progress < interaction.grasp_at + transition) {
    const t = smooth((progress - interaction.grasp_at) / transition);
    return { x: rest.x + (hand.x - rest.x) * t, y: rest.y + (hand.y - rest.y) * t };
  }
  if (progress < interaction.release_at) return hand;
  if (progress < interaction.release_at + transition) {
    const t = smooth((progress - interaction.release_at) / transition);
    return { x: hand.x + (rest.x - hand.x) * t, y: hand.y + (rest.y - hand.y) * t };
  }
  return rest;
}

export const StickInk: React.FC<{
  skeleton: StickSkeleton;
  stroke: string;
  headFill: string;
  hose: number;
  shadowColor: string;
  shadowOpacity: number;
  propInteraction?: CharacterPropInteraction;
  progress?: number;
  fps?: number;
  durationInFrames?: number;
}> = ({
  skeleton, stroke, headFill, hose, shadowColor, shadowOpacity,
  propInteraction, progress = 0, fps = 30, durationInFrames = 90,
}) => {
  const { hip, neck, spineCtrl, headC, headR, armRoot, legRoot, arms, legs, groundY } = skeleton;
  const phone = propInteraction
    ? resolvePhoneAnchor(skeleton, propInteraction, progress, fps, durationInFrames)
    : null;
  return (
    <>
      <ellipse
        cx={hip.x}
        cy={groundY + 6}
        rx={90 * (hose / 8)}
        ry={12 * (hose / 8)}
        fill={shadowColor}
        opacity={shadowOpacity}
      />
      <path d={quadPath(hip, spineCtrl, neck)} fill="none" stroke={stroke} strokeWidth={hose} strokeLinecap="round" />
      {legs.map((l) => (
        <path
          key={`leg-${l.side}`}
          d={quadPath(l.h, l.k, l.f)}
          fill="none"
          stroke={stroke}
          strokeWidth={hose}
          strokeLinecap="round"
        />
      ))}
      {propInteraction ? (
        <>
          <path d="M -174 -78 L -54 -78" stroke={color("text_secondary")} strokeWidth="4" strokeLinecap="round" opacity="0.75" />
          <path d="M -164 -78 L -164 -24 M -64 -78 L -64 -24" stroke={color("text_secondary")} strokeWidth="4" strokeLinecap="round" opacity="0.55" />
        </>
      ) : null}
      {arms.map((a) => (
        <path
          key={`arm-${a.side}`}
          d={quadPath(a.s, a.e, a.h)}
          fill="none"
          stroke={stroke}
          strokeWidth={hose}
          strokeLinecap="round"
        />
      ))}
      {phone ? (
        <g transform={`translate(${r2(phone.x)} ${r2(phone.y)}) rotate(-8)`}>
          <rect x="-14" y="-25" width="28" height="50" rx="5" fill={color("background_ink")} stroke={color("accent_primary")} strokeWidth="3" />
          <rect x="-10" y="-17" width="20" height="33" rx="2" fill={color("background_base")} />
          <path d="M -4 -21 L 4 -21" stroke={color("text_secondary")} strokeWidth="1.5" strokeLinecap="round" />
          <circle cx="0" cy="20" r="1.8" fill={color("accent_primary")} />
        </g>
      ) : null}
      <circle cx={headC.x} cy={headC.y} r={headR} fill={headFill} stroke={stroke} strokeWidth={hose} />
    </>
  );
};

function locomotionTravel(
  action: CharacterAction,
  track: CharacterActionCue[],
  progress: number,
  durationInFrames: number,
  fps: number,
): number {
  if (durationInFrames <= 1) return 0;
  const end = Math.max(0, Math.min(1, progress));
  const speed = (current: CharacterAction) =>
    current === "walking" ? WALK_INK_GAIT.speed :
    current === "running" ? RUN_INK_GAIT.speed : 0;
  let cursor = 0;
  let current = action;
  let distance = 0;
  for (const cue of track) {
    const segmentEnd = Math.min(end, cue.at);
    if (segmentEnd > cursor) {
      distance += (segmentEnd - cursor) * (durationInFrames - 1) / fps * speed(current);
    }
    if (cue.at >= end) return distance;
    cursor = cue.at;
    current = cue.action;
  }
  if (end > cursor) {
    distance += (end - cursor) * (durationInFrames - 1) / fps * speed(current);
  }
  return distance;
}

export const CharacterFigure: React.FC<{
  seed?: string;
  archetype?: CharacterArchetype;
  style?: CharacterStyle;
  pose?: CharacterPose;
  action?: CharacterAction;
  actionTrack?: CharacterActionCue[];
  propInteraction?: CharacterPropInteraction;
  accentRole?: ColorRole;
  accented?: boolean;
  scale?: number;
}> = ({
  seed = "character",
  archetype = "figure",
  style = "flat_cartoon",
  pose = "standing",
  action = "idle",
  actionTrack = [],
  propInteraction,
  accentRole = "accent_primary",
  accented = false,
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

  const entranceSpan = Math.max(1, Math.round(brand.motion.entrance_seconds * fps));
  const popT = Math.min(1.15, frame / entranceSpan);
  const pop = springPop(popT);
  const entrance = entranceProgress(frame, fps);
  const progress = durationInFrames > 1 ? frame / (durationInFrames - 1) : 0;

  if (stickman) {
    const skeleton = stickSkeletonWithTrack({
      action,
      pose,
      frame,
      fps,
      phase,
      progress,
      entrance: Math.min(1, popT * 1.6),
      durationInFrames,
    }, actionTrack);
    const hose = 8 * Math.max(0.3, Math.min(1.05, pop));
    const popScale = Math.max(0.02, pop);
    const feetX = skeleton.hip.x;
    return (
      <svg
        width={340 * scale}
        height={420 * scale}
        viewBox="-170 -260 340 420"
        style={{
          transform: `translateX(${r2(locomotionTravel(action, actionTrack, progress, durationInFrames, fps))}px) scaleX(${action === "turning" ? 1 - Math.min(1, progress / 0.35) * 0.55 : 1})`,
          overflow: "visible",
        }}
      >
        <g
          transform={`translate(${feetX} ${STICK_GROUND}) scale(${r2(popScale)}) translate(${-feetX} ${-STICK_GROUND})`}
          opacity={Math.min(1, popT * 3)}
        >
          <StickInk
            skeleton={skeleton}
            stroke={stroke}
            headFill={accented ? accent : color("background_base")}
            hose={hose}
            shadowColor={archetype === "shadow" ? accent : color("background_ink")}
            shadowOpacity={archetype === "shadow" ? 0.16 * pop : 0.3 * pop}
            propInteraction={propInteraction}
            progress={progress}
            fps={fps}
            durationInFrames={durationInFrames}
          />
        </g>
      </svg>
    );
  }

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

export const STICK_LINE_X0 = 120;
export const STICK_LINE_X1 = 960;

export type StickMember = {
  seed: string;
  action: CharacterAction;
  pose: CharacterPose;
  actionTrack?: CharacterActionCue[];
  accented: boolean;
  stagePosition: "left" | "center" | "right";
};

export const StickEnsemble: React.FC<{
  members: StickMember[];
  systemLine?: boolean;
  joinedHands?: boolean;
  accentPulse?: boolean;
}> = ({ members, systemLine = false, joinedHands = false, accentPulse = false }) => {
  const frame = useCurrentFrame();
  const { durationInFrames, fps } = useVideoConfig();
  const accent = color("accent_primary");
  const ink = color("text_primary");
  const W = 1080;
  const H = 1920;
  const memberScale = members.length > 2 ? 0.82 : 1;
  const stageX = (position: string) =>
    (position === "left" ? 0.19 : position === "right" ? 0.81 : 0.5) * W;
  const groundY = H - 304 * memberScale;

  const duration = durationInFrames / fps;
  const pulseT = accentPulse ? Math.min(1, frame / fps / Math.max(0.5, duration * 0.75)) : 0;
  const pulseX = STICK_LINE_X0 + pulseT * (STICK_LINE_X1 - STICK_LINE_X0);

  const skeletons = members.map((member, index) => {
    const randoms = seededFloats(member.seed, 2);
    const phase = randoms[0] * Math.PI * 2;
    const entranceSpan = Math.max(1, Math.round(brand.motion.entrance_seconds * fps));
    const delay = Math.round(index * brand.motion.stagger_seconds * fps);
    const popT = Math.min(1.15, Math.max(0, (frame - delay) / entranceSpan));
    const progress = durationInFrames > 1 ? Math.min(1, Math.max(0, frame - delay) / (durationInFrames - 1)) : 0;
    const skeleton = stickSkeletonWithTrack({
      action: member.action,
      pose: member.pose,
      frame: frame - delay,
      fps,
      phase,
      progress,
      entrance: Math.min(1, popT * 1.6),
      durationInFrames,
    }, member.actionTrack);
    return { member, index, phase, popT, skeleton, xC: stageX(member.stagePosition) };
  });

  const world = (entry: (typeof skeletons)[number]) =>
    toWorld(entry.skeleton, entry.xC, groundY, memberScale);

  const ordered = [...skeletons].sort((a, b) => a.xC - b.xC);
  const orderOf = new Map(ordered.map((entry, position) => [entry.index, position]));
  const claspedSides = (entry: (typeof skeletons)[number]): number[] => {
    if (!joinedHands) return [];
    const position = orderOf.get(entry.index) ?? 0;
    const sides: number[] = [];
    if (position < ordered.length - 1) sides.push(1);
    if (position > 0) sides.push(-1);
    return sides;
  };

  const toWorldPt = (entry: (typeof skeletons)[number], p: Pt): Pt => ({
    x: entry.xC + p.x * memberScale,
    y: groundY + (p.y - STICK_GROUND) * memberScale,
  });

  const clasps: { d: string; opacity: number }[] = [];
  if (joinedHands) {
    for (let i = 0; i < ordered.length - 1; i += 1) {
      const ea = ordered[i];
      const eb = ordered[i + 1];
      const [ax, ay] = limb(ea.skeleton.armRoot.x, ea.skeleton.armRoot.y, UPPER_ARM, 36);
      const [ahx, ahy] = limb(ax, ay, FOREARM, 55);
      const [bx, by] = limb(eb.skeleton.armRoot.x, eb.skeleton.armRoot.y, UPPER_ARM, -36);
      const [bhx, bhy] = limb(bx, by, FOREARM, -55);
      const sa = toWorldPt(ea, ea.skeleton.armRoot);
      const sea = toWorldPt(ea, { x: ax, y: ay });
      const sha = toWorldPt(ea, { x: ahx, y: ahy });
      const sb = toWorldPt(eb, eb.skeleton.armRoot);
      const seb = toWorldPt(eb, { x: bx, y: by });
      const shb = toWorldPt(eb, { x: bhx, y: bhy });
      const clasp: Pt = { x: (sha.x + shb.x) / 2, y: (sha.y + shb.y) / 2 };
      const dx = clasp.x - sea.x;
      const dy = clasp.y - sea.y;
      const lenA = Math.max(1, Math.hypot(dx, dy));
      const lenB = Math.max(1, Math.hypot(clasp.x - seb.x, clasp.y - seb.y));
      const elbowB: Pt = {
        x: clasp.x - (dx / lenA) * lenB,
        y: clasp.y - (dy / lenA) * lenB,
      };
      clasps.push({ d: quadPath(sa, sea, clasp), opacity: Math.min(springPop(ea.popT), springPop(eb.popT)) });
      clasps.push({ d: quadPath(sb, elbowB, clasp), opacity: Math.min(springPop(ea.popT), springPop(eb.popT)) });
    }
  }

  const hose = 8 * memberScale;

  return (
    <svg
      width="100%"
      height="100%"
      viewBox={`0 0 ${W} ${H}`}
      preserveAspectRatio="xMidYMax meet"
      style={{ position: "absolute", inset: 0, overflow: "visible" }}
    >
      {systemLine ? (
        <line
          x1={STICK_LINE_X0}
          y1={groundY}
          x2={STICK_LINE_X1}
          y2={groundY}
          stroke={color("text_secondary")}
          strokeWidth={4}
          strokeLinecap="round"
          opacity={0.55}
        />
      ) : null}
      {accentPulse ? (
        <>
          <line
            x1={STICK_LINE_X0}
            y1={groundY}
            x2={r2(pulseX)}
            y2={groundY}
            stroke={accent}
            strokeWidth={5}
            strokeLinecap="round"
          />
          <circle cx={r2(pulseX)} cy={groundY} r={7} fill={accent} />
        </>
      ) : null}
      {skeletons.map((entry) => {
        const s = world(entry);
        const pop = springPop(entry.popT);
        const bump =
          accentPulse && pulseT > 0 && pulseT < 1
            ? -16 * Math.exp(-(((pulseX - s.hip.x) / 70) ** 2))
            : 0;
        const popScale = Math.max(0.02, pop);
        const sides = claspedSides(entry);
        const inkSkeleton =
          sides.length > 0 ? { ...s, arms: s.arms.filter((arm) => !sides.includes(arm.side)) } : s;
        return (
          <g key={`${entry.member.seed}-${entry.index}`} transform={`translate(0 ${r2(bump)})`}>
            <g
              transform={`translate(${r2(s.hip.x)} ${r2(groundY)}) scale(${r2(popScale)}) translate(${r2(-s.hip.x)} ${r2(-groundY)})`}
              opacity={Math.min(1, entry.popT * 3)}
            >
              <StickInk
                skeleton={inkSkeleton}
                stroke={ink}
                headFill={entry.member.accented ? accent : color("background_base")}
                hose={hose * Math.max(0.3, Math.min(1.05, pop))}
                shadowColor={color("background_ink")}
                shadowOpacity={0.3 * pop}
              />
            </g>
          </g>
        );
      })}
      {clasps.map((clasp, index) => (
        <path
          key={`clasp-${index}`}
          d={clasp.d}
          fill="none"
          stroke={ink}
          strokeWidth={hose}
          strokeLinecap="round"
          opacity={r2(clasp.opacity)}
        />
      ))}
    </svg>
  );
};

export const GroundLine: React.FC<{ accentPulse?: boolean }> = ({ accentPulse = false }) => {
  const frame = useCurrentFrame();
  const { durationInFrames, fps } = useVideoConfig();
  const accent = color("accent_primary");
  const x0 = 390;
  const x1 = 690;
  const y = 1466;
  const duration = durationInFrames / fps;
  const pulseT = accentPulse ? Math.min(1, frame / fps / Math.max(0.5, duration * 0.75)) : 0;
  const pulseX = x0 + pulseT * (x1 - x0);
  return (
    <svg
      width="100%"
      height="100%"
      viewBox="0 0 1080 1920"
      preserveAspectRatio="xMidYMax meet"
      style={{ position: "absolute", inset: 0, overflow: "visible" }}
    >
      <line x1={x0} y1={y} x2={x1} y2={y} stroke={color("text_secondary")} strokeWidth={4} strokeLinecap="round" opacity={0.55} />
      {accentPulse ? (
        <>
          <line x1={x0} y1={y} x2={r2(pulseX)} y2={y} stroke={accent} strokeWidth={5} strokeLinecap="round" />
          <circle cx={r2(pulseX)} cy={y} r={7} fill={accent} />
        </>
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
