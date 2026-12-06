import React from "react";
import {
  AbsoluteFill,
  interpolate,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";

type Props = { title: string; scenes: string[] };

export const ScriptVideo: React.FC<Props> = ({ title, scenes }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const safeScenes = scenes.length ? scenes : ["Add a script to begin."];
  const sceneFrames = Math.max(1, Math.floor(durationInFrames / (safeScenes.length + 1)));
  const isTitle = frame < sceneFrames;
  const sceneIndex = Math.min(
    safeScenes.length - 1,
    Math.max(0, Math.floor((frame - sceneFrames) / sceneFrames))
  );
  const localFrame = isTitle ? frame : (frame - sceneFrames) % sceneFrames;
  const opacity = interpolate(
    localFrame,
    [0, 12, sceneFrames - 12, sceneFrames],
    [0, 1, 1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );
  const translateY = interpolate(localFrame, [0, 18], [55, 0], {
    extrapolateRight: "clamp",
  });
  const text = isTitle ? title : safeScenes[sceneIndex];

  return (
    <AbsoluteFill
      style={{
        background: "linear-gradient(145deg, #101014 0%, #242438 55%, #111827 100%)",
        color: "white",
        justifyContent: "center",
        alignItems: "center",
        padding: 100,
      }}
    >
      <AbsoluteFill
        style={{
          opacity: 0.18,
          backgroundImage:
            "radial-gradient(circle at 20% 25%, #df1377 0, transparent 32%), radial-gradient(circle at 80% 75%, #4169e1 0, transparent 35%)",
        }}
      />
      <div
        style={{
          position: "absolute",
          top: 100,
          left: 80,
          right: 80,
          display: "flex",
          justifyContent: "space-between",
          fontFamily: "Arial",
          fontSize: 28,
          letterSpacing: 8,
          color: "#f7a4ca",
        }}
      >
        <span>VIKARA</span>
        <span>STORY / 001</span>
      </div>
      <div
        style={{
          position: "relative",
          maxWidth: 900,
          textAlign: "center",
          fontFamily: "Arial, sans-serif",
          fontWeight: 800,
          fontSize: isTitle ? 92 : 76,
          lineHeight: 1.12,
          opacity,
          transform: `translateY(${translateY}px)`,
        }}
      >
        {text}
      </div>
      <div
        style={{
          position: "absolute",
          bottom: 110,
          left: 80,
          right: 80,
          height: 5,
          background: "rgba(255,255,255,.18)",
        }}
      >
        <div
          style={{
            height: "100%",
            width: `${(frame / durationInFrames) * 100}%`,
            background: "#df1377",
          }}
        />
      </div>
    </AbsoluteFill>
  );
};
