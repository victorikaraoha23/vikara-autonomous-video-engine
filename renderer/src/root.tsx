import React from "react";
import { Composition } from "remotion";
import { StickmanFilm } from "./stickman-film";

export const RemotionRoot: React.FC = () => (
  <Composition
    id="StickmanFilm"
    component={StickmanFilm}
    durationInFrames={1800}
    fps={30}
    width={1080}
    height={1920}
    defaultProps={{ title: "OpenMontage", fps: 30, totalFrames: 1800, scenes: [] }}
    calculateMetadata={({ props }) => ({ durationInFrames: props.totalFrames })}
  />
);
