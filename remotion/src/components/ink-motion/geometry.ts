/**
 * OpenMontage Ink Motion drawing geometry.
 *
 * Adapted from concepts in JDhruv14/line-art-animation (MIT License).
 * Upstream: https://github.com/JDhruv14/line-art-animation
 * Copyright (c) 2026 JDhruv14. See THIRD_PARTY_NOTICES.md.
 *
 * Pure geometry only: no DOM mutation, browser clock, randomness or React state.
 */

export type Vec2 = readonly [number, number];

export interface LimbGeometry {
  /** Paper-filled silhouette between the two ink contours. */
  fillPath: string;
  /** Two open ink contours; deliberately not joined at either end. */
  strokePaths: readonly [string, string];
}

const clamp = (value: number, min: number, max: number): number =>
  Math.max(min, Math.min(max, value));

const fmt = (value: number): string => {
  const rounded = Math.round(value * 100) / 100;
  return Object.is(rounded, -0) ? "0" : String(rounded);
};

const pointString = (point: Vec2): string => `${fmt(point[0])} ${fmt(point[1])}`;

export function distance(a: Vec2, b: Vec2): number {
  return Math.hypot(b[0] - a[0], b[1] - a[1]);
}

/** Minimum-jerk interpolation with bounded input. */
export function minJerk(progress: number): number {
  const t = clamp(progress, 0, 1);
  return t * t * t * (10 + t * (-15 + 6 * t));
}

/** Point at a distance from origin, where 0° points down and positive angles face +x. */
export function hang(from: Vec2, length: number, degrees: number): [number, number] {
  const radians = (degrees * Math.PI) / 180;
  return [
    from[0] + length * Math.sin(radians),
    from[1] + length * Math.cos(radians),
  ];
}

/**
 * Two-bone inverse kinematics. bend=1 selects the +normal solution,
 * bend=-1 selects the opposite solution. Target distance is clamped to the
 * reachable annulus to avoid NaN and impossible joint positions.
 */
export function solveTwoBoneJoint(
  root: Vec2,
  target: Vec2,
  upperLength: number,
  lowerLength: number,
  bend: 1 | -1 = 1,
): [number, number] {
  if (!(upperLength > 0) || !(lowerLength > 0)) {
    throw new RangeError("Bone lengths must be positive.");
  }

  const dx = target[0] - root[0];
  const dy = target[1] - root[1];
  const rawDistance = Math.hypot(dx, dy);
  const minReach = Math.abs(upperLength - lowerLength) + 1e-6;
  const maxReach = upperLength + lowerLength - 1e-6;
  const reach = clamp(rawDistance, minReach, maxReach);
  const angle = rawDistance > 1e-9 ? Math.atan2(dy, dx) : 0;
  const cosine = clamp(
    (upperLength ** 2 + reach ** 2 - lowerLength ** 2) /
      (2 * upperLength * reach),
    -1,
    1,
  );
  const offset = Math.acos(cosine);
  const jointAngle = angle + bend * offset;
  return [
    root[0] + upperLength * Math.cos(jointAngle),
    root[1] + upperLength * Math.sin(jointAngle),
  ];
}

function quadraticPoint(start: Vec2, control: Vec2, end: Vec2, t: number): [number, number] {
  const u = 1 - t;
  return [
    u * u * start[0] + 2 * u * t * control[0] + t * t * end[0],
    u * u * start[1] + 2 * u * t * control[1] + t * t * end[1],
  ];
}

function offsetCurve(points: readonly Vec2[], halfWidth: number, side: 1 | -1): [number, number][] {
  return points.map((point, index) => {
    const previous = points[Math.max(0, index - 1)];
    const next = points[Math.min(points.length - 1, index + 1)];
    const dx = next[0] - previous[0];
    const dy = next[1] - previous[1];
    const magnitude = Math.hypot(dx, dy) || 1;
    return [
      point[0] - (dy / magnitude) * halfWidth * side,
      point[1] + (dx / magnitude) * halfWidth * side,
    ];
  });
}

/**
 * Creates the characteristic open-double-stroke ink limb:
 * a paper-filled curved band with two separate outline strokes.
 * A two-point input is valid; a three-point input uses the middle point as a bend.
 */
export function createLimbGeometry(
  joints: readonly Vec2[],
  width: number,
  penWidth = 1.35,
  samples = 16,
  endGap: readonly [number, number] = [0.4, 0.9],
): LimbGeometry {
  if (joints.length < 2 || joints.length > 3) {
    throw new RangeError("A limb requires two endpoints and at most one bend point.");
  }
  if (!(width > penWidth) || !(penWidth > 0)) {
    throw new RangeError("Limb width must be greater than a positive pen width.");
  }
  if (!Number.isInteger(samples) || samples < 2 || samples > 128) {
    throw new RangeError("Limb samples must be an integer between 2 and 128.");
  }
  if (endGap.some((gap) => !Number.isFinite(gap) || gap < 0)) {
    throw new RangeError("Limb end gaps must be finite and non-negative.");
  }

  const start = joints[0];
  const end = joints[joints.length - 1];
  const midpoint: Vec2 = [(start[0] + end[0]) / 2, (start[1] + end[1]) / 2];
  const control: Vec2 =
    joints.length === 3
      ? [
          joints[1][0] + 0.55 * (joints[1][0] - midpoint[0]),
          joints[1][1] + 0.55 * (joints[1][1] - midpoint[1]),
        ]
      : midpoint;

  const centerline = Array.from({ length: samples + 1 }, (_, index) =>
    quadraticPoint(start, control, end, index / samples),
  );
  const halfWidth = (width - penWidth) / 2;
  const left = offsetCurve(centerline, halfWidth, 1);
  const right = offsetCurve(centerline, halfWidth, -1);

  const fillPath = `M ${left.map(pointString).join(" L ")} L ${right
    .slice()
    .reverse()
    .map(pointString)
    .join(" L ")} Z`;

  const trim = (points: readonly Vec2[], gap: number): readonly Vec2[] => {
    const count = Math.max(1, Math.min(points.length - 1, Math.round(gap * 2)));
    return points.slice(0, points.length - count);
  };
  const stroke = (points: readonly Vec2[], gap: number): string =>
    `M ${trim(points, gap).map(pointString).join(" L ")}`;

  return {
    fillPath,
    strokePaths: [stroke(left, endGap[0]), stroke(right, endGap[1])],
  };
}
