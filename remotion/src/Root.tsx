import React from "react";
import { Composition } from "remotion";
import { SceneClip, type SceneProps } from "./SceneClip";
import { FamilyScene, type FamilySceneProps } from "./FamilyScene";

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

const defaultFamilyProps: FamilySceneProps = {
  scene: {
    scene_id: "scene_001",
    type: "cinematic_hook",
    duration_seconds: 3,
    headline: "Your brain is predicting everything you see.",
    kicker: null,
    motif: "particles",
    transition_in: "mask_reveal",
    transition_out: "directional_wipe",
  },
  fps: 30,
  width: 1080,
  height: 1920,
};

function familyMetadata({ props }: { props: FamilySceneProps }) {
  return {
    durationInFrames: Math.max(
      1,
      Math.round(props.scene.duration_seconds * props.fps),
    ),
    fps: props.fps,
    width: props.width,
    height: props.height,
  };
}

export const RemotionRoot: React.FC = () => (
  <>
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
          Math.round(props.scene.duration_seconds * props.fps),
        ),
        fps: props.fps,
        width: props.width,
        height: props.height,
      })}
    />
    <Composition
      id="FamilyScene"
      component={FamilyScene}
      durationInFrames={90}
      fps={30}
      width={1080}
      height={1920}
      defaultProps={defaultFamilyProps}
      calculateMetadata={familyMetadata}
    />
  </>
);
