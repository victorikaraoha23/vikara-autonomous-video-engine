import React from "react";
import { Composition } from "remotion";
import { ScriptVideo } from "./ScriptVideo";

export const RemotionRoot: React.FC = () => (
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
);
