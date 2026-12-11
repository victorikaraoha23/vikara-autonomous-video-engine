# Animation choreography

The engine uses two complementary animation systems. Straightforward motion
(positions, fades, entrances) is computed with frame-pure math in
`remotion/src/lib/motion.ts` and inside each scene component. Coordinated
multi-element choreography (staggered entrances, synchronized sequences, SVG
path morphing) uses GSAP through a deterministic bridge in
`remotion/src/lib/gsap.ts` and `remotion/src/lib/choreography.ts`.

## Determinism contract

Every GSAP timeline in this repository must obey the following rules. They
make the rendered output a pure function of the frame number, so Remotion can
render any frame in any order and reproduce it exactly.

1. **Paused timelines only.** Timelines are created with
   `createPausedTimeline()`, which returns a paused timeline at time zero.
   Nothing ever calls `play()`, `restart()` or relies on the GSAP ticker; the
   ticker has `lagSmoothing(0)` so no wall-clock drift can leak in.
2. **Seek, never step.** State is applied per frame with
   `seekToFrame(timeline, frame, fps)`, which pauses and seeks to
   `frame / fps` with events suppressed. The React hook
   `useGsapTimeline()` (`remotion/src/lib/useGsapTimeline.ts`) does this in a
   layout effect and kills the timeline on unmount, so repeated scene
   rendering leaks nothing.
3. **Explicit start values.** Choreography builders use `fromTo` with
   explicit start and end values. Lazy `from()` tweens record start values on
   first render, which makes state depend on frame order, so they are not
   used.
4. **No randomness at build time.** Timeline construction is deterministic.
   Any variation comes from seeded utilities (`seededFloats`, `mulberry32`)
   evaluated outside GSAP.
5. **Single ownership.** GSAP owns exactly the properties it tweens. Scene
   components keep owning their internal animation, `SceneTransition` owns
   exits, and the ambient `CameraMove` / `DirectedCamera` own camera motion.
   `GsapReveal` (`remotion/src/components/choreography.tsx`) animates only its
   own wrapper's opacity and y-offset.

## Brand eases

`registerBrandEases()` registers every curve from the brand motion tokens as
a GSAP ease named `brand.<curve>` (for example `brand.entrance`,
`brand.standard`). The brand token file stays the single source of truth for
motion feel; GSAP code never hardcodes easing curves.

## SVG morphing

`morphPath()` tweens a plain `{ d }` state object between two path strings
that must have identical command structure (validated, mismatch throws). The
component applies the interpolated value to the SVG element itself, e.g.:

```tsx
const morph = useRef({ d: FROM_D }).current;
useGsapTimeline((tl) => morphPath(tl, morph, FROM_D, TO_D, { fps, durationFrames: 30 }), [fps]);
useLayoutEffect(() => {
  pathRef.current?.setAttribute("d", morph.d);
});
```

This avoids the window-gated `attr` plugin entirely and keeps the tween
testable in plain Node.

## Choreography builders

`remotion/src/lib/choreography.ts` provides `entranceChoreography`,
`staggerChoreography` (brand stagger interval), `exitChoreography` and
`morphPath`. All take durations in frames and an `fps`, convert to seconds
internally, and use brand eases. Use them only where coordinated sequencing
genuinely helps the storytelling; simple single-element motion stays with the
native frame math.

## Tests

`remotion/tests/choreography.test.ts` runs with `npm test` (vitest, Node) and
verifies:

- identical entrance, stagger, exit and morph states when frames are seeked
  in ascending, descending and shuffled order;
- timelines stay paused and the global GSAP clock never advances while
  seeking;
- staggered elements complete on the brand stagger interval;
- brand eases are registered from the token file exactly once;
- `morphPath` rejects mismatched path structures;
- killed timelines return the global timeline to its baseline child count.

CI runs this suite in the `test` job between the Remotion type-check and the
composition validation.
