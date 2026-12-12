import React from "react";
import { Composition } from "remotion";
import { SceneClip, type SceneProps } from "./SceneClip";
import { FamilyScene, type FamilySceneProps } from "./FamilyScene";
import { DocumentaryScene, type DocumentarySceneProps } from "./DocumentaryScene";
import { InkLocomotionBenchmark } from "./InkLocomotionBenchmark";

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

const defaultDocumentaryProps: DocumentarySceneProps = {
  scene: {
    scene_id: "scene_001",
    type: "documentary_vignette",
    duration_seconds: 6,
    keyword_label: "CHILDHOOD 50,000 YEARS AGO",
    environment: "field",
    figures: [{ action: "walking", pose: "standing", garment: "hide" }],
    props: [],
    label: null,
  },
  fps: 30,
  width: 1080,
  height: 1920,
};

function documentaryMetadata({ props }: { props: DocumentarySceneProps }) {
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
    <Composition
      id="DocumentaryScene"
      component={DocumentaryScene}
      durationInFrames={180}
      fps={30}
      width={1080}
      height={1920}
      defaultProps={defaultDocumentaryProps}
      calculateMetadata={documentaryMetadata}
    />
    <Composition
      id="InkLocomotionBenchmark"
      component={InkLocomotionBenchmark}
      durationInFrames={150}
      fps={30}
      width={1080}
      height={1920}
    />
  </>
);
