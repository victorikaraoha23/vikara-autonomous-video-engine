import { afterEach, describe, expect, it } from "vitest";
import { gsap } from "gsap";
import { CustomEase } from "gsap/CustomEase";
import brandTokens from "../src/brand/loop_lore.v1.json";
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
