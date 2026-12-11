import type { gsap } from "gsap";
import { brand } from "../brand/tokens";
import { frameToSeconds } from "./gsap";

export interface EntranceOptions {
  fps: number;
  delayFrames?: number;
  durationFrames?: number;
  rise?: number;
}

export function entranceChoreography(
  tl: gsap.core.Timeline,
  targets: gsap.TweenTarget,
  { fps, delayFrames = 0, durationFrames, rise = 24 }: EntranceOptions,
): gsap.core.Timeline {
  const span = durationFrames ?? Math.max(1, Math.round(brand.motion.entrance_seconds * fps));
  return tl.fromTo(
    targets,
    { opacity: 0, y: rise },
    {
      opacity: 1,
      y: 0,
      duration: frameToSeconds(span, fps),
      ease: "brand.entrance",
      immediateRender: true,
    },
    frameToSeconds(delayFrames, fps),
  );
}

export interface StaggerOptions extends EntranceOptions {
  staggerSeconds?: number;
}

export function staggerChoreography(
  tl: gsap.core.Timeline,
  targets: gsap.TweenTarget,
  { fps, delayFrames = 0, durationFrames, rise = 24, staggerSeconds }: StaggerOptions,
): gsap.core.Timeline {
  const span = durationFrames ?? Math.max(1, Math.round(brand.motion.entrance_seconds * fps));
  const each = staggerSeconds ?? brand.motion.stagger_seconds;
  return tl.fromTo(
    targets,
    { opacity: 0, y: rise },
    {
      opacity: 1,
      y: 0,
      duration: frameToSeconds(span, fps),
      ease: "brand.entrance",
      immediateRender: true,
      stagger: { each, from: "start" },
    },
    frameToSeconds(delayFrames, fps),
  );
}

export interface ExitOptions {
  fps: number;
  durationInFrames: number;
  delayFrames?: number;
  drop?: number;
}

export function exitChoreography(
  tl: gsap.core.Timeline,
  targets: gsap.TweenTarget,
  { fps, durationInFrames, delayFrames = 0, drop = 12 }: ExitOptions,
): gsap.core.Timeline {
  const span = Math.max(1, Math.round(brand.motion.exit_seconds * fps));
  const start = Math.max(0, durationInFrames - span);
  return tl.to(
    targets,
    {
      opacity: 0,
      y: `+=${drop}`,
      duration: frameToSeconds(span, fps),
      ease: "brand.exit",
    },
    frameToSeconds(start + delayFrames, fps),
  );
}

const COMMAND_PATTERN = /[mlvhqcsaztd][^mlvhqcsaztd]*/gi;

export interface MorphState {
  d: string;
}

export function morphPath(
  tl: gsap.core.Timeline,
  state: MorphState,
  fromD: string,
  toD: string,
  { fps, delayFrames = 0, durationFrames }: { fps: number; delayFrames?: number; durationFrames?: number },
): gsap.core.Timeline {
  const commands = (d: string): string[] => (d.match(COMMAND_PATTERN) ?? []).map((c) => c[0].toLowerCase());
  if (JSON.stringify(commands(fromD)) !== JSON.stringify(commands(toD))) {
    throw new Error("morphPath: paths must have identical command structure");
  }
  const span = durationFrames ?? Math.max(1, Math.round(brand.motion.entrance_seconds * fps));
  return tl.fromTo(
    state,
    { d: fromD },
    {
      d: toD,
      duration: frameToSeconds(span, fps),
      ease: "brand.standard",
      immediateRender: true,
    },
    frameToSeconds(delayFrames, fps),
  );
}
