import { Easing } from "remotion";
import { brand } from "../brand/tokens";

export type Bezier = [number, number, number, number];

export function easing(name: string): (t: number) => number {
  const curve = brand.motion.easing[name];
  if (!curve || curve.length !== 4) {
    throw new Error(`Unknown easing curve: ${name}`);
  }
  return Easing.bezier(curve[0], curve[1], curve[2], curve[3]);
}

export function entranceProgress(frame: number, fps: number): number {
  const span = Math.max(1, Math.round(brand.motion.entrance_seconds * fps));
  return easing("entrance")(Math.min(1, frame / span));
}

export function exitProgress(frame: number, durationFrames: number, fps: number): number {
  const span = Math.max(1, Math.round(brand.motion.exit_seconds * fps));
  return 1 - easing("exit")(Math.min(1, Math.max(0, (frame - (durationFrames - span)) / span)));
}

export function staggered(index: number, frame: number, fps: number): number {
  const delay = Math.round(index * brand.motion.stagger_seconds * fps);
  const span = Math.max(1, Math.round(brand.motion.entrance_seconds * fps));
  return easing("entrance")(Math.min(1, Math.max(0, (frame - delay) / span)));
}

export function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function seededFloats(seed: string, count: number): number[] {
  let hash = 2166136261;
  for (let i = 0; i < seed.length; i += 1) {
    hash ^= seed.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  const rng = mulberry32(hash);
  return Array.from({ length: count }, () => rng());
}
