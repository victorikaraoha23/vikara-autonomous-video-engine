// @vitest-environment jsdom
import { describe, expect, it, vi } from "vitest";
import React, { act } from "react";
import { createRoot } from "react-dom/client";

vi.mock("../src/brand/fonts", () => ({ ensureBrandFonts: () => {} }));

const renderState = { frame: 0, fps: 30, durationInFrames: 90 };

const MockAbsoluteFill = React.forwardRef<
  HTMLDivElement,
  { children?: React.ReactNode; style?: React.CSSProperties }
>(function MockAbsoluteFill({ children, style }, ref) {
  return (
    <div ref={ref} style={style}>
      {children}
    </div>
  );
});

vi.mock("remotion", async (importOriginal) => {
  const actual = await importOriginal<typeof import("remotion")>();
  return {
    ...actual,
    AbsoluteFill: MockAbsoluteFill,
    useCurrentFrame: () => renderState.frame,
    useVideoConfig: () => ({
      fps: renderState.fps,
      width: 1080,
      height: 1920,
      durationInFrames: renderState.durationInFrames,
    }),
  };
});

const { CharacterFigure, SpeechBubble } = await import("../src/components/characters");

type FigureProps = React.ComponentProps<typeof CharacterFigure> & { frame: number };

async function renderFigure(props: FigureProps): Promise<string> {
  renderState.frame = props.frame;
  const container = document.createElement("div");
  const root = createRoot(container);
  const { frame: _frame, ...figureProps } = props;
  await act(async () => {
    root.render(<CharacterFigure {...figureProps} />);
  });
  const svg = container.querySelector("svg");
  expect(svg).not.toBeNull();
  const html = svg!.innerHTML;
  await act(async () => {
    root.unmount();
  });
  return html;
}

describe("CharacterFigure", () => {
  it("grounds every archetype with a contact shadow ellipse", async () => {
    for (const archetype of ["figure", "shadow", "outline"] as const) {
      const html = await renderFigure({ archetype, frame: 30 });
      expect(html).toContain("<ellipse");
    }
  });

  it("renders hesitating differently from idle at the same frame", async () => {
    const idle = await renderFigure({ action: "idle" as const, frame: 45 });
    const hesitating = await renderFigure({ action: "hesitating" as const, frame: 45 });
    expect(hesitating).not.toEqual(idle);
  });

  it("renders each new action differently from idle at the same frame", async () => {
    const idle = await renderFigure({ action: "idle" as const, frame: 45 });
    for (const action of [
      "running",
      "pointing",
      "presenting",
      "thinking",
      "celebrating",
    ] as const) {
      const html = await renderFigure({ action, frame: 45 });
      expect(html).not.toEqual(idle);
    }
  });

  it("renders stickman differently from the flat cartoon at the same frame", async () => {
    const flat = await renderFigure({ style: "flat_cartoon" as const, frame: 45 });
    const stickman = await renderFigure({ style: "stickman" as const, frame: 45 });
    expect(stickman).not.toEqual(flat);
  });

  it("keeps the stickman figure line-drawn on a transparent body", async () => {
    const html = await renderFigure({ style: "stickman" as const, frame: 45 });
    expect(html).toMatch(/<circle[^>]*fill="transparent"/);
    expect(html).toMatch(/<path[^>]*fill="transparent"/);
  });

  it("pops the speech bubble in with its text", async () => {
    renderState.frame = 2;
    const early = document.createElement("div");
    const earlyRoot = createRoot(early);
    await act(async () => {
      earlyRoot.render(<SpeechBubble text="Not again." />);
    });
    const earlyHtml = early.firstElementChild!.outerHTML;
    renderState.frame = 30;
    const late = document.createElement("div");
    const lateRoot = createRoot(late);
    await act(async () => {
      lateRoot.render(<SpeechBubble text="Not again." />);
    });
    const lateHtml = late.firstElementChild!.outerHTML;
    await act(async () => {
      earlyRoot.unmount();
      lateRoot.unmount();
    });
    expect(earlyHtml).toContain("Not again.");
    expect(earlyHtml).toContain("opacity: 0");
    expect(lateHtml).toContain("Not again.");
    expect(lateHtml).toContain("opacity: 1");
    expect(lateHtml).not.toEqual(earlyHtml);
  });

  it("renders the speech bubble deterministically for the same frame", async () => {
    renderState.frame = 20;
    const first = document.createElement("div");
    const firstRoot = createRoot(first);
    await act(async () => {
      firstRoot.render(<SpeechBubble text="Perfect." />);
    });
    const firstHtml = first.firstElementChild!.outerHTML;
    const second = document.createElement("div");
    const secondRoot = createRoot(second);
    await act(async () => {
      secondRoot.render(<SpeechBubble text="Perfect." />);
    });
    const secondHtml = second.firstElementChild!.outerHTML;
    await act(async () => {
      firstRoot.unmount();
      secondRoot.unmount();
    });
    expect(secondHtml).toEqual(firstHtml);
  });

  it("is deterministic for the same frame", async () => {
    const first = await renderFigure({ action: "walking" as const, frame: 20 });
    const second = await renderFigure({ action: "walking" as const, frame: 20 });
    expect(second).toEqual(first);
  });
});
