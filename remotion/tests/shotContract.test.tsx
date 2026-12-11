// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import React, { act } from "react";
import { createRoot, type Root } from "react-dom/client";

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

const { resolveShotExecution, framingTransform, lightingOverlay, colorTreatmentFilter } =
  await import("../src/lib/shotContract");
const { FamilyScene } = await import("../src/FamilyScene");

function baseScene(
  shot: Record<string, unknown>,
  env?: Record<string, unknown>,
): Record<string, unknown> {
  return {
    scene_id: "scene_test",
    type: "environment_scene",
    duration_seconds: 3,
    transition_in: "cut",
    transition_out: "cut",
    label: "a space that grows",
    environment: env ?? { kind: "corridor", motion: "static", intensity: 0.5 },
    shot,
  };
}

describe("resolveShotExecution", () => {
  it("resolves director language into executable actions", () => {
    const execution = resolveShotExecution({
      shot_type: "close_up",
      camera_movement: "push_in",
      subject_action: "she walks through the corridor",
      environment_action: "the walls expand outward",
      background_action: "dust drifts through the light",
      lighting_direction: "back_light",
      color_treatment: "signature_accent",
    });
    expect(execution.subjectAction).toBe("walking");
    expect(execution.environmentAction).toBe("expanding");
    expect(execution.backgroundAction).toBe("drifting");
    expect(execution.shotType).toBe("close_up");
    expect(execution.cameraMovement).toBe("push_in");
    expect(execution.lightingDirection).toBe("back_light");
    expect(execution.colorTreatment).toBe("signature_accent");
    expect(execution.unsupported).toEqual([]);
  });

  it("reports unsupported requests instead of silently defaulting", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    const execution = resolveShotExecution(
      { subject_action: "cartwheels across the ceiling" },
      "scene_warn",
    );
    expect(execution.subjectAction).toBe("idle");
    expect(execution.unsupported).toHaveLength(1);
    expect(warn).toHaveBeenCalledTimes(1);
    expect(String(warn.mock.calls[0][0])).toContain("scene_warn");
    warn.mockRestore();
  });

  it("warns only once per scene id", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    resolveShotExecution({ subject_action: "cartwheels" }, "scene_once");
    resolveShotExecution({ subject_action: "cartwheels" }, "scene_once");
    expect(warn).toHaveBeenCalledTimes(1);
    warn.mockRestore();
  });

  it("different shot types produce different framing transforms", () => {
    const values = new Set(
      ["establishing", "wide", "medium", "close_up", "insert"].map(framingTransform),
    );
    expect(values.size).toBeGreaterThanOrEqual(4);
  });

  it("lighting directions produce different overlays", () => {
    const values = new Set(
      ["front", "side", "back_light", "top", "under", "ambient"].map(lightingOverlay),
    );
    expect(values.size).toBeGreaterThanOrEqual(5);
  });

  it("color treatments produce different filters", () => {
    const values = new Set(
      ["neutral", "warm_accent", "cold_accent", "high_contrast", "muted", "signature_accent"].map(
        colorTreatmentFilter,
      ),
    );
    expect(values.size).toBeGreaterThanOrEqual(5);
  });
});

describe("FamilyScene shot execution", () => {
  let roots: Array<{ root: Root; container: HTMLElement }> = [];

  beforeEach(() => {
    renderState.frame = 0;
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
  });

  function mount(scene: Record<string, unknown>): HTMLElement {
    const container = document.createElement("div");
    document.body.appendChild(container);
    const root = createRoot(container);
    act(() => {
      root.render(
        React.createElement(FamilyScene, {
          scene: scene as never,
          fps: 30,
          width: 1080,
          height: 1920,
        }),
      );
    });
    roots.push({ root, container });
    return container;
  }

  const transforms = (container: HTMLElement): string[] =>
    Array.from(container.querySelectorAll<HTMLElement>("*"))
      .map((el) => el.style.transform)
      .filter((t) => t && t !== "none");

  it("renders meaningfully different output for different shot instructions", () => {
    renderState.frame = 40;
    const closeUp = mount(
      baseScene({
        shot_type: "close_up",
        camera_movement: "push_in",
        subject_action: "waits",
        environment_action: "the corridor recedes behind her",
        color_treatment: "muted",
        lighting_direction: "under",
      }),
    );
    const wide = mount(
      baseScene({
        shot_type: "wide",
        camera_movement: "pan_right",
        subject_action: "waits",
        environment_action: "the corridor recedes behind her",
        color_treatment: "high_contrast",
        lighting_direction: "back_light",
      }),
    );

    const closeUpTransforms = transforms(closeUp).join("|");
    const wideTransforms = transforms(wide).join("|");
    expect(closeUpTransforms).toContain("1.18");
    expect(wideTransforms).not.toContain("1.18");
    expect(closeUpTransforms).not.toBe(wideTransforms);

    const closeUpStyles = closeUp.querySelector<HTMLElement>(
      "[style*='saturate(0.72)']",
    );
    expect(closeUpStyles).not.toBeNull();
    const wideStyles = wide.querySelector<HTMLElement>(
      "[style*='contrast(1.18)']",
    );
    expect(wideStyles).not.toBeNull();
  });

  it("applies shot environment action when the scene environment is static", () => {
    renderState.frame = 10;
    const shotDriven = mount(
      baseScene({
        shot_type: "medium",
        camera_movement: "static",
        environment_action: "the walls loop back endlessly",
      }),
    );
    const shotDrivenHtml = shotDriven.innerHTML;
    for (const { root, container } of roots) {
      act(() => {
        root.unmount();
      });
      container.remove();
    }
    roots = [];

    const declared = mount(
      baseScene({}, { kind: "corridor", motion: "looping", intensity: 0.5 }),
    );
    expect(declared.innerHTML).toBe(shotDrivenHtml);

    const plain = mount(baseScene({}));
    expect(plain.innerHTML).not.toBe(shotDrivenHtml);
  });

  it("renders without a shot plan", () => {
    renderState.frame = 5;
    const container = mount(baseScene({}));
    expect(container.innerHTML).toContain("a space that grows");
  });
});
