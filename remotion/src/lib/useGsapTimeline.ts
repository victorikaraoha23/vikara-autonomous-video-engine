import { useLayoutEffect, useRef } from "react";
import { useCurrentFrame, useVideoConfig } from "remotion";
import type { gsap } from "gsap";
import { createPausedTimeline, seekToFrame, type TimelineBuilder } from "./gsap";

/**
 * Builds a paused GSAP timeline inside useLayoutEffect so the build callback
 * always runs after the caller's refs are attached, rebuilds whenever `deps`
 * change (killing the previous timeline first), and re-seeks to the current
 * Remotion frame on every frame change. Because seeks are absolute and the
 * timeline is never played, any frame order produces identical results.
 */
export function useGsapTimeline(
  build: TimelineBuilder,
  deps: unknown[] = [],
): gsap.core.Timeline | null {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const buildRef = useRef(build);
  buildRef.current = build;
  const timelineRef = useRef<gsap.core.Timeline | null>(null);

  useLayoutEffect(() => {
    const timeline = createPausedTimeline(buildRef.current);
    timelineRef.current = timeline;
    seekToFrame(timeline, frame, fps);
    return () => {
      timeline.kill();
      timelineRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- caller-owned deps
  }, deps);

  useLayoutEffect(() => {
    const timeline = timelineRef.current;
    if (timeline) {
      seekToFrame(timeline, frame, fps);
    }
  }, [frame, fps]);

  return timelineRef.current;
}
