// @vitest-environment jsdom
import { describe, expect, it, vi } from "vitest";
import React, { act } from "react";
import { createRoot } from "react-dom/client";

vi.mock("../src/brand/fonts", () => ({ ensureBrandFonts: () => {} }));

const renderState = { frame: 0, fps: 30, durationInFrames: 180 };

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

const { DocumentaryScene } = await import("../src/DocumentaryScene");

type SceneProps = React.ComponentProps<typeof DocumentaryScene> & { frame: number };

async function renderScene(props: SceneProps): Promise<{ html: string }> {
  renderState.frame = props.frame;
  const container = document.createElement("div");
  const root = createRoot(container);
  const { frame: _frame, ...sceneProps } = props;
  await act(async () => {
    root.render(<DocumentaryScene {...sceneProps} />);
  });
  const svg = container.querySelector("svg");
  expect(svg).not.toBeNull();
  const html = svg!.innerHTML;
  await act(async () => {
    root.unmount();
  });
  return { html };
}

const baseScene = {
  scene_id: "doc_001",
  type: "documentary_vignette",
  duration_seconds: 6,
  keyword_label: "CHILDHOOD 50,000 YEARS AGO",
  environment: "field",
  figures: [{ action: "walking", pose: "standing", garment: "hide" }],
  props: [],
  label: null,
};

const baseProps = {
  fps: 30,
  width: 1080,
  height: 1920,
};

describe("DocumentaryScene", () => {
  it("renders a light warm paper world, not a dark one", async () => {
    const { html } = await renderScene({ ...baseProps, scene: { ...baseScene }, frame: 30 });
    expect(html).toContain("#F5EFE2");
    expect(html).toContain("#D9C39A");
    expect(html).toContain("#A9BF7E");
  });

  it("draws ink stick figures with the shared hose weight", async () => {
    const { html } = await renderScene({ ...baseProps, scene: { ...baseScene }, frame: 30 });
    expect(html).toContain('stroke="#232323"');
    expect(html).toContain('stroke-width="20.4"');
    expect(html).not.toContain("<line ");
    expect(html).not.toContain("<line>");
    expect(html).toContain(" Q ");
  });

  it("dresses hide-garment figures in brown with ink stroke", async () => {
    const { html } = await renderScene({ ...baseProps, scene: { ...baseScene }, frame: 30 });
    expect(html).toContain("#8B5E3C");
  });

  it("leaves bare figures undressed", async () => {
    const { html } = await renderScene({
      ...baseProps,
      scene: { ...baseScene, figures: [{ action: "idle", pose: "standing", garment: "none" }] },
      frame: 30,
    });
    expect(html).not.toContain("#8B5E3C");
  });

  it("renders the uppercase keyword label and underline", async () => {
    const { html } = await renderScene({ ...baseProps, scene: { ...baseScene }, frame: 30 });
    expect(html).toContain("CHILDHOOD 50,000 YEARS AGO");
    expect(html).toContain('height="7"');
  });

  it("renders each environment variant without crashing", async () => {
    for (const environment of ["field", "forest", "camp", "cave", "winter", "river"]) {
      const { html } = await renderScene({
        ...baseProps,
        scene: { ...baseScene, environment },
        frame: 40,
      });
      expect(html.length).toBeGreaterThan(500);
    }
  });

  it("renders winter snowfall as white flakes", async () => {
    const { html } = await renderScene({
      ...baseProps,
      scene: { ...baseScene, environment: "winter" },
      frame: 40,
    });
    expect(html).toContain("#FFFFFF");
  });

  it("renders declared props like fire and tent", async () => {
    const { html } = await renderScene({
      ...baseProps,
      scene: { ...baseScene, environment: "camp", props: ["fire", "tent"] },
      frame: 40,
    });
    expect(html).toContain("#E8985A");
  });

  it("stages up to five figures on the shared ground", async () => {
    const five = Array.from({ length: 5 }, (_, i) => ({
      action: i % 2 === 0 ? "idle" : "walking",
      pose: "standing",
      garment: "hide",
    }));
    const { html } = await renderScene({
      ...baseProps,
      scene: { ...baseScene, figures: five },
      frame: 30,
    });
    const shadows = html.match(/opacity="0.08"/g) ?? [];
    expect(shadows.length).toBe(5);
  });

  it("pops figures in with the spring entrance", async () => {
    const early = await renderScene({ ...baseProps, scene: { ...baseScene }, frame: 0 });
    const settled = await renderScene({ ...baseProps, scene: { ...baseScene }, frame: 40 });
    const scaleOf = (html: string) => {
      const match = html.match(/stroke="#232323" stroke-width="([\d.]+)"/);
      return match ? Number(match[1]) : 0;
    };
    expect(scaleOf(early.html)).toBeLessThan(scaleOf(settled.html));
    expect(scaleOf(settled.html)).toBeGreaterThan(0);
  });

  it("keeps the caption band clear of figures", async () => {
    const { html } = await renderScene({ ...baseProps, scene: { ...baseScene }, frame: 40 });
    const groundY = 1920 - 470;
    const cyMatches = [...html.matchAll(/cy="([\d.]+)"/g)].map((m) => Number(m[1]));
    const figureCircles = cyMatches.filter((cy) => cy > groundY + 40);
    expect(figureCircles.filter((cy) => cy > 1920 - 380)).toHaveLength(0);
  });

  it("is deterministic for the same frame", async () => {
    const first = await renderScene({ ...baseProps, scene: { ...baseScene }, frame: 25 });
    const second = await renderScene({ ...baseProps, scene: { ...baseScene }, frame: 25 });
    expect(first.html).toBe(second.html);
  });
});
