import { afterEach, describe, expect, it } from "vitest";
import { gsap } from "gsap";
import { CustomEase } from "gsap/CustomEase";
import brandTokens from "../src/brand/loop_lore.v1.json";
import { resolvePhoneAnchor, stickSkeleton, stickSkeletonWithTrack } from "../src/components/characters";
import {
  createPausedTimeline,
  frameToSeconds,
  registerBrandEases,
  seekToFrame,
} from "../src/lib/gsap";
import {
  entranceChoreography,
  exitChoreography,
  morphPath,
  staggerChoreography,
} from "../src/lib/choreography";

const FPS = 30;

interface Prop {
  x: number;
  y: number;
  opacity: number;
}

function makeTargets(count: number): Prop[] {
  return Array.from({ length: count }, () => ({ x: 0, y: 40, opacity: 0 }));
}

function snapshot(targets: Prop[]): Array<Pick<Prop, "x" | "y" | "opacity">> {
  return targets.map(({ x, y, opacity }) => ({ x, y, opacity }));
}

const FRAMES = [0, 2, 5, 11, 15, 22, 30, 44, 60, 71];

function statesAcrossFrames(
  build: (tl: gsap.core.Timeline) => void,
  targets: Prop[],
  order: number[],
): string {
  const tl = createPausedTimeline(build);
  for (const frame of order) seekToFrame(tl, frame, FPS);
  const states: string[] = [];
  for (const frame of FRAMES) {
    seekToFrame(tl, frame, FPS);
    states.push(JSON.stringify(snapshot(targets)));
  }
  return states.join("|");
}

describe("frameToSeconds", () => {
  it("converts frames deterministically and clamps negatives", () => {
    expect(frameToSeconds(30, 30)).toBe(1);
    expect(frameToSeconds(45, 30)).toBe(1.5);
    expect(frameToSeconds(-7, 30)).toBe(0);
  });
});

describe("paused timeline determinism", () => {
  afterEach(() => {
    gsap.globalTimeline.getChildren(true, true, false).forEach((child) => child.kill());
  });

  it("creates timelines paused at time zero", () => {
    const tl = createPausedTimeline();
    expect(tl.paused()).toBe(true);
    expect(tl.time()).toBe(0);
    seekToFrame(tl, 12, FPS);
    expect(tl.paused()).toBe(true);
  });

  it("never advances the global clock while seeking", () => {
    const targets = makeTargets(2);
    const tl = createPausedTimeline((tl) => entranceChoreography(tl, targets, { fps: FPS }));
    const before = gsap.globalTimeline.time();
    for (let frame = 0; frame < 90; frame += 1) seekToFrame(tl, frame, FPS);
    expect(gsap.globalTimeline.time()).toBe(before);
  });

  it("renders identical entrance states in any seek order", () => {
    const run = (order: number[]) => {
      const targets = makeTargets(2);
      return statesAcrossFrames(
        (tl) => entranceChoreography(tl, targets, { fps: FPS, rise: 40 }),
        targets,
        order,
      );
    };
    const ascending = run([...FRAMES]);
    expect(run([...FRAMES].reverse())).toBe(ascending);
    expect(run([44, 0, 30, 71, 5, 22, 60, 11, 15, 2])).toBe(ascending);
  });

  it("renders identical stagger states in any seek order", () => {
    const run = (order: number[]) => {
      const targets = makeTargets(4);
      return statesAcrossFrames(
        (tl) => staggerChoreography(tl, targets, { fps: FPS, rise: 18 }),
        targets,
        order,
      );
    };
    const ascending = run([...FRAMES]);
    expect(run([...FRAMES].reverse())).toBe(ascending);
    expect(run([30, 2, 60, 0, 44, 15, 71, 5, 22, 11])).toBe(ascending);
  });

  it("renders identical exit states in any seek order", () => {
    const run = (order: number[]) => {
      const targets = makeTargets(2);
      const tl = createPausedTimeline((tl) => {
        entranceChoreography(tl, targets, { fps: FPS });
        exitChoreography(tl, targets, { fps: FPS, durationInFrames: 90 });
      });
      for (const frame of order) seekToFrame(tl, frame, FPS);
      const states: string[] = [];
      for (const frame of FRAMES) {
        seekToFrame(tl, frame, FPS);
        states.push(JSON.stringify(snapshot(targets)));
      }
      return states.join("|");
    };
    const ascending = run([...FRAMES]);
    expect(run([...FRAMES].reverse())).toBe(ascending);
  });

  it("staggers element completion by the brand stagger interval", () => {
    const targets = makeTargets(3);
    const tl = createPausedTimeline((tl) => staggerChoreography(tl, targets, { fps: FPS, rise: 18 }));
    seekToFrame(tl, 16, FPS);
    expect(targets[0].opacity).toBe(1);
    expect(targets[0].y).toBe(0);
    expect(targets[2].opacity).toBeLessThan(1);
    seekToFrame(tl, 21, FPS);
    for (const target of targets) {
      expect(target.opacity).toBe(1);
      expect(target.y).toBe(0);
    }
  });
});

describe("brand eases", () => {
  it("registers every brand easing curve exactly once", () => {
    registerBrandEases();
    for (const name of Object.keys(brandTokens.motion.easing)) {
      expect(typeof CustomEase.get(`brand.${name}`)).toBe("function");
    }
    registerBrandEases();
    expect(CustomEase.get("brand.entrance")(0)).toBe(0);
    expect(CustomEase.get("brand.entrance")(1)).toBe(1);
  });
});

describe("morphPath", () => {
  it("interpolates path data in a frame-order-independent way", () => {
    const from = "M0,0 L10,0 L10,10";
    const to = "M0,0 L30,0 L30,30";
    const run = (order: number[]) => {
      const state = { d: from };
      const tl = createPausedTimeline((tl) => morphPath(tl, state, from, to, { fps: FPS, durationFrames: 30 }));
      for (const frame of order) seekToFrame(tl, frame, FPS);
      const states: string[] = [];
      for (const frame of [0, 7, 15, 30]) {
        seekToFrame(tl, frame, FPS);
        states.push(state.d);
      }
      return states.join("|");
    };
    const ascending = run([0, 7, 15, 30]);
    expect(run([30, 0, 15, 7])).toBe(ascending);
    expect(ascending.split("|")[0]).toBe(from);
    expect(ascending.split("|")[3]).toBe(to);
    const midX = Number(ascending.split("|")[1].match(/L([0-9.]+),/)?.[1]);
    expect(midX).toBeGreaterThan(10);
    expect(midX).toBeLessThan(30);
  });

  it("rejects paths with mismatched command structure", () => {
    const state = { d: "" };
    const tl = createPausedTimeline();
    expect(() =>
      morphPath(tl, state, "M0,0 L10,10", "M0,0 C1,1 2,2 3,3", { fps: FPS }),
    ).toThrow(/identical command structure/);
  });
});

describe("timeline cleanup", () => {
  it("kill returns the global timeline to its baseline child count", () => {
    const baseline = gsap.globalTimeline.getChildren(true, true, false).length;
    const timelines: gsap.core.Timeline[] = [];
    for (let i = 0; i < 25; i += 1) {
      const targets = makeTargets(1);
      timelines.push(createPausedTimeline((tl) => entranceChoreography(tl, targets, { fps: FPS })));
    }
    expect(gsap.globalTimeline.getChildren(true, true, false).length).toBe(baseline + 25);
    timelines.forEach((tl) => tl.kill());
    expect(gsap.globalTimeline.getChildren(true, true, false).length).toBe(baseline);
  });
});



describe("timed character action tracks", () => {
  const base = {
    action: "idle" as const,
    pose: "sitting" as const,
    fps: FPS,
    phase: 0.4,
    entrance: 1,
    durationInFrames: 90,
  };
  const track = [
    { at: 0.2, action: "reaching" as const, transition_seconds: 0.3 },
    { at: 0.6, action: "thinking" as const, pose: "hunched" as const, transition_seconds: 0.2 },
  ];

  it("changes actions at normalized scene times and blends the transition window", () => {
    const before = stickSkeletonWithTrack({ ...base, frame: 10, progress: 10 / 89 });
    const during = stickSkeletonWithTrack({ ...base, frame: 20, progress: 20 / 89 }, track);
    const after = stickSkeletonWithTrack({ ...base, frame: 40, progress: 40 / 89 }, track);
    expect(before.arms[1].h.x).not.toBe(during.arms[1].h.x);
    expect(after.arms[1].h.x).not.toBe(during.arms[1].h.x);
  });

  it("produces identical skeletons regardless of frame seek order", () => {
    const frames = [0, 18, 20, 25, 40, 54, 60, 75, 89];
    const run = (order: number[]) => {
      const snapshots = new Map<number, string>();
      for (const frame of order) {
        const skeleton = stickSkeletonWithTrack(
          { ...base, frame, progress: frame / 89 },
          track,
        );
        snapshots.set(frame, JSON.stringify(skeleton));
      }
      return frames.map((frame) => snapshots.get(frame)).join("|");
    };
    expect(run([...frames].reverse())).toBe(run(frames));
  });
});



describe("deterministic phone prop interaction", () => {
  const interaction = {
    prop: "phone" as const,
    hand: "right" as const,
    grasp_at: 0.2,
    release_at: 0.7,
    transition_seconds: 0.2,
  };

  const skeletonAt = (x: number, y: number) => {
    const base = stickSkeleton({
      action: "idle",
      pose: "sitting",
      frame: 0,
      fps: FPS,
      phase: 0,
      progress: 0,
      entrance: 1,
    });
    return {
      ...base,
      arms: base.arms.map((arm) =>
        arm.side === 1 ? { ...arm, h: { x, y } } : arm,
      ),
    };
  };

  it("keeps the phone on the desk before grasp and after release", () => {
    const skeleton = skeletonAt(40, -90);
    expect(resolvePhoneAnchor(skeleton, interaction, 0.1, FPS, 91)).toEqual({ x: -118, y: -102 });
    expect(resolvePhoneAnchor(skeleton, interaction, 0.9, FPS, 91)).toEqual({ x: -118, y: -102 });
  });

  it("attaches the phone to the right hand while held", () => {
    expect(resolvePhoneAnchor(skeletonAt(40, -90), interaction, 0.4, FPS, 91)).toEqual({ x: 40, y: -90 });
    expect(resolvePhoneAnchor(skeletonAt(80, -50), interaction, 0.5, FPS, 91)).toEqual({ x: 80, y: -50 });
  });

  it("moves the phone continuously through grasp and release windows", () => {
    const skeleton = skeletonAt(40, -90);
    const duringGrasp = resolvePhoneAnchor(skeleton, interaction, 0.23, FPS, 91);
    const duringRelease = resolvePhoneAnchor(skeleton, interaction, 0.73, FPS, 91);
    expect(duringGrasp.x).toBeGreaterThan(-118);
    expect(duringGrasp.x).toBeLessThan(40);
    expect(duringRelease.x).toBeGreaterThan(-118);
    expect(duringRelease.x).toBeLessThan(40);
  });
});


describe("Ink Motion locomotion integration", () => {
  const base = {
    pose: "standing" as const,
    fps: FPS,
    phase: 0.4,
    progress: 0,
    entrance: 1,
    durationInFrames: 120,
  };

  it("keeps both feet above the ground and preserves rig segment lengths", () => {
    for (const action of ["walking", "running"] as const) {
      for (const frame of [0, 7, 15, 23, 31, 47, 63, 89]) {
        const skeleton = stickSkeleton({ ...base, action, frame });
        expect(skeleton.legs).toHaveLength(2);
        for (const leg of skeleton.legs) {
          expect(Math.hypot(leg.k.x - leg.h.x, leg.k.y - leg.h.y)).toBeCloseTo(68, 1);
          expect(Math.hypot(leg.f.x - leg.k.x, leg.f.y - leg.k.y)).toBeCloseTo(62, 1);
          expect(leg.f.y).toBeLessThanOrEqual(116.001);
        }
      }
    }
  });

  it("produces the same locomotion skeleton when frames are evaluated out of order", () => {
    const frames = [0, 5, 12, 19, 30, 44, 60, 75, 89, 110];
    const run = (order: number[]) => {
      const snapshots = new Map<number, string>();
      for (const frame of order) {
        snapshots.set(frame, JSON.stringify(stickSkeleton({
          ...base,
          action: "walking",
          frame,
          progress: frame / 119,
        })));
      }
      return frames.map((frame) => snapshots.get(frame)).join("|");
    };
    expect(run([...frames].reverse())).toBe(run(frames));
    expect(run([60, 0, 89, 12, 110, 5, 75, 19, 44, 30])).toBe(run(frames));
  });
});
