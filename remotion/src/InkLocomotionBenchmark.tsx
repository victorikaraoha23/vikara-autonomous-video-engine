import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { CharacterFigure } from "./components/characters";
import { color, fontStack, brand } from "./brand/tokens";

const ACTION_TRACK = [
  { at: 0, action: "walking" as const, transition_seconds: 0.12 },
  { at: 0.28, action: "idle" as const, transition_seconds: 0.16 },
  { at: 0.4, action: "turning" as const, transition_seconds: 0.12 },
  { at: 0.5, action: "walking" as const, transition_seconds: 0.16 },
];

const WALK_SPEED = 38.7;
const TURN_START = 0.4;
const TURN_END = 0.5;
const DIRECTION_CHANGE_DISTANCE = (TURN_START * 149 / 30) * WALK_SPEED;

export const InkLocomotionBenchmark: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const progress = durationInFrames > 1 ? frame / (durationInFrames - 1) : 0;
  const turnT = Math.max(0, Math.min(1, (progress - TURN_START) / (TURN_END - TURN_START)));
  const easedTurn = turnT * turnT * (3 - 2 * turnT);
  const facing = 1 - 2 * easedTurn;
  const travelBeforeTurn = DIRECTION_CHANGE_DISTANCE;
  const travelAfterTurn = Math.max(0, progress - TURN_END) * (durationInFrames - 1) / fps * WALK_SPEED;
  const totalTravel = travelBeforeTurn + travelAfterTurn;
  const offset = DIRECTION_CHANGE_DISTANCE * (1 - facing);

  const phaseLabel =
    progress < 0.28 ? "01  WALK" :
    progress < 0.4 ? "02  STOP" :
    progress < 0.5 ? "03  TURN" :
    "04  WALK BACK";

  return (
    <AbsoluteFill style={{ background: color("background_ink"), color: color("text_primary") }}>
      <div style={{ position: "absolute", top: 190, left: 0, right: 0, textAlign: "center" }}>
        <div style={{
          fontFamily: fontStack(brand.typography.display),
          fontSize: 26,
          fontWeight: 700,
          letterSpacing: 7,
          color: color("accent_primary"),
        }}>INK MOTION / BENCHMARK 01</div>
        <div style={{
          marginTop: 22,
          fontFamily: fontStack(brand.typography.display),
          fontSize: 54,
          fontWeight: 700,
          letterSpacing: 1,
        }}>LOCOMOTION</div>
        <div style={{
          marginTop: 16,
          fontFamily: fontStack(brand.typography.body),
          fontSize: 24,
          color: color("text_secondary"),
          letterSpacing: 3,
        }}>{phaseLabel}</div>
      </div>

      <div style={{
        position: "absolute",
        left: 370,
        bottom: 390,
        width: 340,
        height: 420,
        transform: `translateX(${offset}px) scaleX(${facing})`,
        transformOrigin: "center bottom",
      }}>
        <CharacterFigure
          seed="ink-locomotion-benchmark"
          style="stickman"
          action="idle"
          pose="standing"
          actionTrack={ACTION_TRACK}
          accented
        />
      </div>

      <svg
        width="1080"
        height="1920"
        viewBox="0 0 1080 1920"
        style={{ position: "absolute", inset: 0 }}
      >
        <line x1="150" y1="1490" x2="930" y2="1490"
          stroke={color("text_secondary")} strokeWidth="3" opacity="0.55" />
        <line x1="150" y1="1490" x2="930" y2="1490"
          stroke={color("accent_primary")} strokeWidth="3" opacity="0.18" />
        <circle cx="540" cy="1490" r="5" fill={color("accent_primary")} opacity="0.8" />
      </svg>

      <div style={{
        position: "absolute",
        bottom: 190,
        left: 0,
        right: 0,
        textAlign: "center",
        fontFamily: fontStack(brand.typography.body),
        fontSize: 20,
        color: color("text_secondary"),
        letterSpacing: 2,
      }}>WALK  →  STOP  →  TURN  →  WALK BACK</div>
    </AbsoluteFill>
  );
};
