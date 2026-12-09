import React from "react";
import {
  AbsoluteFill,
  interpolate,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";

export type SceneProps = {
  scene: {
    scene_id: string;
    duration_seconds: number;
    title: string;
    subtitle?: string | null;
    background: "dark" | "light" | "gradient";
    animation: "fade_up" | "typewriter" | "zoom";
  };
  fps: number;
  width: number;
  height: number;
};

const BACKGROUNDS: Record<SceneProps["scene"]["background"], string> = {
  dark: "#101014",
  light: "#f5f5f7",
  gradient:
    "linear-gradient(145deg, #101014 0%, #242438 55%, #111827 100%)",
};

export const SceneClip: React.FC<SceneProps> = ({ scene }) => {
  const frame = useCurrentFrame();
  const { durationInFrames, fps } = useVideoConfig();
  const isLight = scene.background === "light";
  const textColor = isLight ? "#101014" : "white";
  const accent = isLight ? "#b3116a" : "#df1377";

  const fade = interpolate(
    frame,
    [0, Math.round(fps * 0.4), durationInFrames - Math.round(fps * 0.4), durationInFrames],
    [0, 1, 1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );

  const translateY = interpolate(frame, [0, Math.round(fps * 0.5)], [55, 0], {
    extrapolateRight: "clamp",
  });
  const scale = interpolate(
    frame,
    [0, Math.round(fps * 0.6)],
    scene.animation === "zoom" ? [0.85, 1] : [1, 1],
    { extrapolateRight: "clamp" }
  );
  const typedChars =
    scene.animation === "typewriter"
      ? Math.floor((frame / Math.max(1, durationInFrames - fps)) * scene.title.length)
      : scene.title.length;
  const visibleTitle = scene.title.slice(0, Math.max(1, typedChars));

  return (
    <AbsoluteFill
      style={{
        background: BACKGROUNDS[scene.background],
        color: textColor,
        justifyContent: "center",
        alignItems: "center",
        padding: 100,
      }}
    >
      {scene.background === "gradient" ? (
        <AbsoluteFill
          style={{
            opacity: 0.18,
            backgroundImage:
              "radial-gradient(circle at 20% 25%, #df1377 0, transparent 32%), radial-gradient(circle at 80% 75%, #4169e1 0, transparent 35%)",
          }}
        />
      ) : null}
      <div
        style={{
          position: "relative",
          maxWidth: 900,
          textAlign: "center",
          fontFamily: "Arial, sans-serif",
          fontWeight: 800,
          fontSize: 76,
          lineHeight: 1.12,
          opacity: fade,
          transform: `translateY(${translateY}px) scale(${scale})`,
        }}
      >
        {visibleTitle}
      </div>
      {scene.subtitle ? (
        <div
          style={{
            position: "absolute",
            bottom: 260,
            left: 100,
            right: 100,
            textAlign: "center",
            fontFamily: "Arial, sans-serif",
            fontSize: 40,
            opacity: fade * 0.85,
          }}
        >
          {scene.subtitle}
        </div>
      ) : null}
      <div
        style={{
          position: "absolute",
          bottom: 110,
          left: 80,
          right: 80,
          height: 5,
          background: "rgba(127,127,127,.25)",
        }}
      >
        <div
          style={{
            height: "100%",
            width: `${(frame / Math.max(1, durationInFrames)) * 100}%`,
            background: accent,
          }}
        />
      </div>
    </AbsoluteFill>
  );
};
