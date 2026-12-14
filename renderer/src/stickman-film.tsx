import React from "react";
import { AbsoluteFill, OffthreadVideo, Sequence, staticFile, useCurrentFrame } from "remotion";

type Character = { id: string; action: string; x: number; y: number; scale: number; facing: string; is_lead: boolean };
type Caption = { text: string; start_frame: number; end_frame: number };
type Scene = { id: string; src: string; from: number; duration: number; characters: Character[]; captions: Caption[]; hudLocation?: string | null; hudTime?: string | null };
type Props = { title: string; fps: number; totalFrames: number; scenes: Scene[] };

const Stickman: React.FC<{ character: Character }> = ({ character }) => {
  const frame = useCurrentFrame();
  const moving = character.action === "walk" || character.action === "run";
  const speed = character.action === "run" ? 0.44 : 0.23;
  const stride = moving ? Math.sin(frame * speed) * (character.action === "run" ? 28 : 18) : 0;
  const bob = moving ? Math.abs(Math.sin(frame * speed * 2)) * 8 : 0;
  const flip = character.facing === "left" ? -1 : 1;
  const ink = "#101114";
  return <div style={{ position: "absolute", left: character.x * 1080, top: character.y * 1920, width: 150 * character.scale, height: 330 * character.scale, transform: `translate(-50%,-100%) scaleX(${flip}) translateY(${-bob}px)` }}>
    <svg viewBox="0 0 150 330" width="100%" height="100%" style={{ overflow: "visible" }}>
      <g fill="none" stroke={ink} strokeWidth="13" strokeLinecap="round" strokeLinejoin="round">
        <circle cx="75" cy="42" r="30" fill="#F4F1E9" />
        <circle cx="66" cy="38" r="3.8" fill={ink} stroke="none" /><circle cx="84" cy="38" r="3.8" fill={ink} stroke="none" />
        <path d="M75 74 L75 190" />
        <path d={`M75 104 L${35 + stride * .35} 150 L${25 + stride * .6} 205`} />
        <path d={`M75 104 L${115 - stride * .35} 150 L${125 - stride * .6} 205`} />
        <path d={`M75 190 L${48 - stride} 250 L${35 - stride * 1.2} 312`} />
        <path d={`M75 190 L${102 + stride} 250 L${115 + stride * 1.2} 312`} />
      </g>
      {character.is_lead && <path d="M92 92 L105 101 L92 110 Z" fill="#E34B3F" stroke={ink} strokeWidth="4" />}
    </svg>
  </div>;
};

const SceneLayer: React.FC<{ scene: Scene }> = ({ scene }) => {
  const frame = useCurrentFrame();
  const caption = scene.captions.find(c => frame >= c.start_frame && frame < c.end_frame);
  return <AbsoluteFill>
    <OffthreadVideo src={staticFile(scene.src)} muted />
    {scene.characters.map(c => <Stickman key={c.id} character={c} />)}
    <div style={{ position: "absolute", top: 72, left: 64, right: 64, display: "flex", justifyContent: "space-between", color: "white", fontFamily: "Arial", fontSize: 27, fontWeight: 700, textShadow: "0 2px 8px #000" }}>
      <span>LOOP LORE</span><span>{scene.hudLocation ?? ""} {scene.hudTime ?? ""}</span>
    </div>
    {caption && <div style={{ position: "absolute", left: 72, right: 72, bottom: 220, textAlign: "center", color: "white", fontFamily: "Arial", fontWeight: 900, fontSize: 58, lineHeight: 1.12, textShadow: "0 4px 16px #000", background: "rgba(0,0,0,.28)", padding: "24px 28px", borderRadius: 18 }}>{caption.text}</div>}
  </AbsoluteFill>;
};

export const StickmanFilm: React.FC<Props> = ({ totalFrames, scenes }) => {
  const frame = useCurrentFrame();
  return <AbsoluteFill style={{ backgroundColor: "#101114" }}>
    {scenes.map(scene => <Sequence key={scene.id} from={scene.from} durationInFrames={scene.duration}><SceneLayer scene={scene} /></Sequence>)}
    <div style={{ position: "absolute", top: 0, left: 0, right: 0, height: 8, background: "rgba(255,255,255,.25)" }}>
      <div style={{ height: "100%", width: `${Math.min(100, frame / totalFrames * 100)}%`, background: "#E34B3F" }} />
    </div>
  </AbsoluteFill>;
};
