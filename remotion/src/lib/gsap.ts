import { gsap } from "gsap";
import { CustomEase } from "gsap/CustomEase";
import { brand } from "../brand/tokens";

gsap.ticker.lagSmoothing(0);

let easesRegistered = false;

export function registerBrandEases(): void {
  if (easesRegistered) return;
  gsap.registerPlugin(CustomEase);
  for (const [name, curve] of Object.entries(brand.motion.easing)) {
    CustomEase.create(`brand.${name}`, `M0,0 C${curve[0]},${curve[1]} ${curve[2]},${curve[3]} 1,1`);
  }
  easesRegistered = true;
}

export function frameToSeconds(frame: number, fps: number): number {
  return Math.max(0, frame) / fps;
}

export type TimelineBuilder = (tl: gsap.core.Timeline) => void;

export function createPausedTimeline(build?: TimelineBuilder): gsap.core.Timeline {
  registerBrandEases();
  const tl = gsap.timeline({ paused: true });
  if (build) build(tl);
  tl.pause(0);
  return tl;
}

export function seekToFrame(tl: gsap.core.Timeline, frame: number, fps: number): gsap.core.Timeline {
  tl.pause();
  return tl.seek(frameToSeconds(frame, fps), false);
}
