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

const { CharacterFigure } = await import("../src/components/characters");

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

  it("draws cartoon face features on the figure archetype", async () => {
    const html = await renderFigure({ action: "idle" as const, frame: 30 });
    expect((html.match(/<ellipse/g) || []).length).toBeGreaterThanOrEqual(3);
    expect(html).toContain("<path");
  });

  it("omits face features on the shadow archetype", async () => {
    const html = await renderFigure({ archetype: "shadow" as const, action: "idle" as const, frame: 30 });
    expect(html).toContain("<ellipse");
    const figure = await renderFigure({ archetype: "figure" as const, action: "idle" as const, frame: 30 });
    expect(figure.length).toBeGreaterThan(html.length);
  });

  it("draws a distinct expression per action", async () => {
    const idle = await renderFigure({ action: "idle" as const, frame: 40 });
    const reaching = await renderFigure({ action: "reaching" as const, frame: 40 });
    expect(reaching).not.toEqual(idle);
  });

  it("is deterministic for the same frame", async () => {
    const first = await renderFigure({ action: "walking" as const, frame: 20 });
    const second = await renderFigure({ action: "walking" as const, frame: 20 });
    expect(second).toEqual(first);
  });
});
