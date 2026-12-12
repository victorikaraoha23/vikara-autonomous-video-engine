import { describe, expect, it } from "vitest";
import { createLimbGeometry, hang, minJerk, solveTwoBoneJoint } from "../src/components/ink-motion/geometry";
import { createGaitSolver } from "../src/components/ink-motion/gait";

describe("Ink Motion drawing geometry", () => {
  it("creates a filled curved limb and two separate open ink strokes", () => {
    const result = createLimbGeometry([[0, 0], [10, 20], [20, 0]], 8);
    expect(result.fillPath).toMatch(/^M /);
    expect(result.fillPath).toMatch(/ Z$/);
    expect(result.strokePaths).toHaveLength(2);
    expect(result.strokePaths[0]).toMatch(/^M /);
    expect(result.strokePaths[0]).not.toMatch(/ Z$/);
  });

  it("rejects invalid limb geometry", () => {
    expect(() => createLimbGeometry([[0, 0]], 8)).toThrow(/requires two endpoints/);
    expect(() => createLimbGeometry([[0, 0], [1, 1]], 1)).toThrow(/greater than/);
  });

  it("solves a reachable two-bone joint with the requested segment lengths", () => {
    const root: [number, number] = [0, 0];
    const target: [number, number] = [20, 0];
    const joint = solveTwoBoneJoint(root, target, 13, 13, 1);
    expect(Math.hypot(joint[0] - root[0], joint[1] - root[1])).toBeCloseTo(13, 5);
    expect(Math.hypot(target[0] - joint[0], target[1] - joint[1])).toBeCloseTo(13, 5);
  });

  it("clamps unreachable targets instead of producing invalid coordinates", () => {
    const joint = solveTwoBoneJoint([0, 0], [1000, 0], 10, 10);
    expect(joint.every(Number.isFinite)).toBe(true);
    expect(Math.hypot(joint[0], joint[1])).toBeLessThan(10.01);
  });

  it("provides deterministic hanging points and minimum-jerk endpoints", () => {
    expect(hang([0, 0], 10, 0)).toEqual([0, 10]);
    expect(minJerk(0)).toBe(0);
    expect(minJerk(1)).toBe(1);
    expect(minJerk(0.5)).toBeCloseTo(0.5, 8);
  });
});

describe("Ink Motion gait solver", () => {
  it("keeps pose output deterministic regardless of evaluation order", () => {
    const gait = createGaitSolver({ kind: "walk" });
    const frames = [0, 0.1, 0.25, 0.5, 0.75, 1];
    const run = (order: number[]) => {
      const snapshots = new Map<number, string>();
      for (const phase of order) snapshots.set(phase, JSON.stringify(gait.pose(phase)));
      return frames.map((phase) => snapshots.get(phase));
    };
    expect(run([...frames].reverse())).toEqual(run(frames));
  });

  it("uses planted stance feet and produces finite joint coordinates", () => {
    const gait = createGaitSolver({ kind: "walk" });
    for (let index = 0; index <= 100; index += 1) {
      const pose = gait.pose(index / 100);
      expect(pose.feet.every((foot) => foot.ankle.every(Number.isFinite) && foot.knee.every(Number.isFinite))).toBe(true);
      expect(pose.feet.some((foot) => foot.stance)).toBe(true);
    }
  });

  it("supports walk, shuffle and run presets", () => {
    for (const kind of ["walk", "shuffle", "run"] as const) {
      const gait = createGaitSolver({ kind });
      expect(gait.speed).toBeGreaterThan(0);
      expect(gait.pose(0.25).feet).toHaveLength(2);
    }
  });

  it("blends movement to a stable standstill", () => {
    const gait = createGaitSolver();
    const stopped = gait.pose(0.37, 0);
    expect(stopped.feet.every((foot) => foot.stance)).toBe(true);
    expect(stopped.feet.every((foot) => foot.pitch === 0)).toBe(true);
  });

  it("rejects invalid gait configuration", () => {
    expect(() => createGaitSolver({ period: 0 })).toThrow(/period, stride and duty/);
    expect(() => createGaitSolver({ duty: 1 })).toThrow(/period, stride and duty/);
  });
});
