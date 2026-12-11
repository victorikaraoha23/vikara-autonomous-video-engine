// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import React, { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { gsap } from "gsap";

const renderState = { frame: 0, fps: 30 };

const MockAbsoluteFill = React.forwardRef<
  HTMLDivElement,
  { children?: React.ReactNode; style?: React.CSSProperties }
>(function MockAbsoluteFill({ children, style }, ref) {
  return (
    <div ref={ref} data-testid="absolute-fill" style={style}>
      {children}
    </div>
  );
});

vi.mock("remotion", () => ({
  useCurrentFrame: () => renderState.frame,
  useVideoConfig: () => ({ fps: renderState.fps, width: 1080, height: 1920 }),
  AbsoluteFill: MockAbsoluteFill,
}));

const { GsapReveal } = await import("../src/components/choreography");

const FPS = 30;

let roots: Array<{ root: Root; container: HTMLElement; props: Record<string, unknown> }> = [];

function mountHarness(props: Record<string, unknown> = {}): HTMLElement {
  const container = document.createElement("div");
  document.body.appendChild(container);
  const root = createRoot(container);
  act(() => {
    root.render(<GsapReveal {...props}>hello</GsapReveal>);
  });
  roots.push({ root, container, props });
  return container;
}

function renderAgain(container: HTMLElement, props?: Record<string, unknown>): void {
  const entry = roots.find((r) => r.container === container);
  if (!entry) throw new Error("container not mounted");
  if (props) entry.props = props;
  act(() => {
    entry.root.render(<GsapReveal {...entry.props}>hello</GsapReveal>);
  });
}

function unmount(container: HTMLElement): void {
  const entry = roots.find((r) => r.container === container);
  void entry;
  if (!entry) throw new Error("container not mounted");
  act(() => {
    entry.root.unmount();
  });
  roots = roots.filter((r) => r.container !== container);
  container.remove();
}

function readStyle(container: HTMLElement): { opacity: string; transform: string } {
  const el = container.querySelector<HTMLElement>("[data-testid='absolute-fill']");
  if (!el) throw new Error("GsapReveal element not found");
  return {
    opacity: el.style.opacity,
    transform: el.style.transform,
  };
}

function transformY(transform: string): number {
  const t3d = transform.match(/translate3d\(0(?:px)?, (-?[\d.]+)px(?:, 0px)?\)/);
  if (t3d) return Number(t3d[1]);
  const t2d = transform.match(/translate\(0(?:px)?, (-?[\d.]+)px\)/);
  if (t2d) return Number(t2d[1]);
  if (/^translate\(0px\)$/.test(transform.trim())) return 0;
  return Number.NaN;
}

function seek(container: HTMLElement, frame: number, props?: Record<string, unknown>): void {
  renderState.frame = frame;
  renderAgain(container, props);
}

describe("GsapReveal mounted lifecycle", () => {
  beforeEach(() => {
    renderState.frame = 0;
    renderState.fps = FPS;
    (globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  });

  afterEach(() => {
    for (const { root, container } of roots) {
      act(() => {
        root.unmount();
      });
      container.remove();
    }
    roots = [];
    gsap.globalTimeline.getChildren(true, true, false).forEach((child) => child.kill());
  });

  it("animates the real DOM from hidden to settled across initial, intermediate and final frames", () => {
    const container = mountHarness({ rise: 40 });

    seek(container, 0);
    const initial = readStyle(container);
    expect(initial.opacity).toBe("0");
    expect(transformY(initial.transform)).toBe(40);

    seek(container, 8);
    const mid = readStyle(container);
    const midOpacity = Number(mid.opacity);
    expect(midOpacity).toBeGreaterThan(0);
    expect(midOpacity).toBeLessThan(1);
    const midY = transformY(mid.transform);
    expect(midY).toBeGreaterThan(0);
    expect(midY).toBeLessThan(40);

    seek(container, 45);
    const final = readStyle(container);
    expect(final.opacity).toBe("1");
    expect(transformY(final.transform)).toBe(0);
  });

  it("produces identical DOM states regardless of seek order", () => {
    const ascending = mountHarness({ rise: 40 });
    const descending = mountHarness({ rise: 40 });

    const frames = [0, 3, 8, 15, 22, 30, 45, 60];
    for (const frame of frames) {
      seek(ascending, frame);
    }
    for (const frame of [...frames].reverse()) {
      seek(descending, frame);
    }

    for (const frame of frames) {
      seek(ascending, frame);
      const a = readStyle(ascending);
      seek(descending, frame);
      const b = readStyle(descending);
      expect(`${b.opacity}@${b.transform}`).toBe(`${a.opacity}@${a.transform}`);
    }
  });

  it("rebuilds the timeline when deps change", () => {
    const container = mountHarness({ rise: 40 });
    seek(container, 0);
    expect(transformY(readStyle(container).transform)).toBe(40);

    renderState.frame = 0;
    renderAgain(container, { rise: 0 });
    expect(transformY(readStyle(container).transform)).toBe(0);
    expect(readStyle(container).opacity).toBe("0");

    seek(container, 20);
    expect(readStyle(container).opacity).toBe("1");
  });

  it("kills timelines on unmount and does not leak across repeated mounts", () => {
    const baseline = gsap.globalTimeline.getChildren(true, true, false).length;

    for (let cycle = 0; cycle < 5; cycle += 1) {
      const containers: HTMLElement[] = [];
      for (let i = 0; i < 4; i += 1) {
        containers.push(mountHarness({ rise: 20 + cycle }));
      }
      expect(gsap.globalTimeline.getChildren(true, true, false).length).toBe(baseline + 4);
      for (const container of containers) {
        unmount(container);
      }
      expect(gsap.globalTimeline.getChildren(true, true, false).length).toBe(baseline);
    }
  });
});
