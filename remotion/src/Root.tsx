import React from "react";
import { Composition } from "remotion";
import { ScriptVideo } from "./ScriptVideo";
import { SceneClip, type SceneProps } from "./SceneClip";

const defaultSceneProps: SceneProps = {
  scene: {
    scene_id: "scene_001",
    duration_seconds: 3,
    title: "A single scene.",
    subtitle: null,
    background: "gradient",
    animation: "fade_up",
  },
  fps: 30,
  width: 1080,
  height: 1920,
};

export const RemotionRoot: React.FC = () => (
  <>
    <Composition
      id="ScriptVideo"
      component={ScriptVideo}
      durationInFrames={30 * 18}
      fps={30}
      width={1080}
      height={1920}
      defaultProps={{
        title: "A short story",
        scenes: [
          "Ideas become stories.",
          "Stories become motion.",
          "This is the first Vikara video."
        ]
      }}
    />
    <Composition
      id="SceneClip"
      component={SceneClip}
      durationInFrames={90}
      fps={30}
      width={1080}
      height={1920}
      defaultProps={defaultSceneProps}
      calculateMetadata={({ props }) => ({
        durationInFrames: Math.max(
          1,
          Math.round(props.scene.duration_seconds * props.fps)
        ),
        fps: props.fps,
        width: props.width,
        height: props.height,
      })}
    />
  </>
);
