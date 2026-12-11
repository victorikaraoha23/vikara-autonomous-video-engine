import { useLayoutEffect, useMemo, useRef } from "react";
import { useCurrentFrame, useVideoConfig } from "remotion";
import type { gsap } from "gsap";
import { createPausedTimeline, seekToFrame, type TimelineBuilder } from "./gsap";

export function useGsapTimeline(
  build: TimelineBuilder,
  deps: unknown[] = [],
): gsap.core.Timeline {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const buildRef = useRef(build);
  buildRef.current = build;
  const timeline = useMemo(() => createPausedTimeline(buildRef.current), deps);
  useLayoutEffect(() => {
    seekToFrame(timeline, frame, fps);
  }, [timeline, frame, fps]);
  useLayoutEffect(
    () => () => {
      timeline.kill();
    },
    [timeline],
  );
  return timeline;
}
