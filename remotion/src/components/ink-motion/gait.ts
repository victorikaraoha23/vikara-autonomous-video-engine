/**
 * Deterministic walk/run gait solver for Ink Motion.
 *
 * Adapted from concepts in JDhruv14/line-art-animation (MIT License).
 * Upstream: https://github.com/JDhruv14/line-art-animation
 * Copyright (c) 2026 JDhruv14. See THIRD_PARTY_NOTICES.md.
 *
 * This module is frame-pure: pose(phase) depends only on its inputs.
 */

import { minJerk, solveTwoBoneJoint, type Vec2 } from "./geometry";

export type GaitKind = "walk" | "shuffle" | "run";

export interface GaitOptions {
  kind?: GaitKind;
  period?: number;
  duty?: number;
  stride?: number;
  lift?: number;
  heelOff?: number;
  heelKick?: number;
  thigh?: number;
  shin?: number;
  ankleY?: number;
  ground?: number;
  toe?: number;
}

export interface GaitFoot {
  ankle: [number, number];
  knee: [number, number];
  pitch: number;
  stance: boolean;
}

export interface GaitPose {
  hip: [number, number];
  feet: [GaitFoot, GaitFoot];
  front: 0 | 1;
  bob: number;
}

export interface GaitSolver extends Required<GaitOptions> {
  speed: number;
  pose(phase: number, movement?: number): GaitPose;
}

const clamp = (value: number, min: number, max: number): number =>
  Math.max(min, Math.min(max, value));

const smooth = (edge0: number, edge1: number, value: number): number => {
  const t = clamp((value - edge0) / (edge1 - edge0), 0, 1);
  return t * t * (3 - 2 * t);
};

export const GAIT_PRESETS: Record<GaitKind, Required<Omit<GaitOptions, "kind">>> = {
  walk: {
    period: 1,
    duty: 0.62,
    stride: 24,
    lift: 3.4,
    heelOff: 15,
    heelKick: 0,
    thigh: 23,
    shin: 23,
    ankleY: 118.4,
    ground: 120,
    toe: 4.2,
  },
  shuffle: {
    period: 0.9,
    duty: 0.64,
    stride: 18,
    lift: 2.4,
    heelOff: 12,
    heelKick: 0,
    thigh: 23,
    shin: 23,
    ankleY: 116,
    ground: 120,
    toe: 4.2,
  },
  run: {
    period: 0.5,
    duty: 0.36,
    stride: 16,
    lift: 12,
    heelOff: 10,
    heelKick: 3.5,
    thigh: 13,
    shin: 13,
    ankleY: 118,
    ground: 120,
    toe: 3,
  },
};

export function createGaitSolver(options: GaitOptions = {}): GaitSolver {
  const kind = options.kind ?? "walk";
  const config = { ...GAIT_PRESETS[kind], ...options, kind };
  const { period, duty, stride, lift, heelOff, heelKick, thigh, shin, ankleY, ground, toe } = config;

  if (!(period > 0) || !(duty > 0 && duty < 1) || !(stride > 0)) {
    throw new RangeError("Gait period, stride and duty cycle must be positive and duty must be below one.");
  }
  if (!(thigh > 0) || !(shin > 0) || lift < 0 || heelKick < 0) {
    throw new RangeError("Gait bone lengths must be positive and lift/heel kick non-negative.");
  }

  const reach = (thigh + shin) * 0.983;
  const restHip = ankleY - reach;
  const speed = stride / (duty * period);

  const footAt = (inputPhase: number): Omit<GaitFoot, "knee"> => {
    const phase = ((inputPhase % 1) + 1) % 1;
    if (phase < duty) {
      const x = 40 + stride / 2 - (stride * phase) / duty;
      const peel = smooth(duty - 0.14, duty, phase);
      const angle = (heelOff * peel * Math.PI) / 180;
      const offsetX = -toe;
      const offsetY = ankleY - ground;
      return {
        ankle: [
          x + toe + offsetX * Math.cos(angle) - offsetY * Math.sin(angle),
          ground + offsetX * Math.sin(angle) + offsetY * Math.cos(angle),
        ],
        pitch: heelOff * peel,
        stance: true,
      };
    }

    const swing = (phase - duty) / (1 - duty);
    const x =
      40 -
      stride / 2 +
      stride * minJerk(swing) -
      heelKick * Math.sin(Math.PI * Math.min(1, swing * 1.6));
    const y =
      ankleY -
      lift * Math.pow(Math.sin(Math.PI * Math.pow(swing, heelKick ? 0.7 : 1)), 1.2);
    return {
      ankle: [x, y],
      pitch: heelOff * Math.pow(1 - smooth(0, 0.55, swing), 1.4),
      stance: false,
    };
  };

  return {
    ...config,
    speed,
    pose(phase, movement = 1) {
      if (!Number.isFinite(phase) || !Number.isFinite(movement)) {
        throw new RangeError("Gait phase and movement must be finite.");
      }
      const go = clamp(movement, 0, 1);
      const raw = [footAt(phase), footAt(phase + 0.5)];
      if (go < 1) {
        raw.forEach((foot, index) => {
          const rest = 40 + (index ? -2 : 2);
          foot.ankle = [
            rest + (foot.ankle[0] - rest) * go,
            ankleY + (foot.ankle[1] - ankleY) * go,
          ];
          foot.pitch *= go;
          foot.stance = true;
        });
      }

      let hipY = restHip;
      const half = ((phase % 0.5) + 0.5) % 0.5;
      if (heelKick && go >= 1) {
        hipY =
          half < duty
            ? restHip + 1.4 * Math.sin((Math.PI * half) / duty)
            : restHip - 2.6 * Math.sin((Math.PI * (half - duty)) / (0.5 - duty));
      } else {
        for (const foot of raw) {
          if (!foot.stance) continue;
          const dx = foot.ankle[0] - 40;
          hipY = Math.max(hipY, foot.ankle[1] - Math.sqrt(Math.max(1, reach * reach - dx * dx)));
        }
      }

      const hip: [number, number] = [40, hipY];
      const feet = raw.map((foot) => ({
        ...foot,
        knee: solveTwoBoneJoint(hip, foot.ankle as Vec2, thigh, shin, 1),
      })) as [GaitFoot, GaitFoot];
      const front: 0 | 1 = feet[0].ankle[0] >= feet[1].ankle[0] ? 0 : 1;
      return { hip, feet, front, bob: hipY - restHip };
    },
  };
}
