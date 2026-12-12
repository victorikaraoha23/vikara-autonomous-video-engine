import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { CharacterFigure } from "./components/characters";
import { createGaitSolver } from "./components/ink-motion";
import { color, fontStack, brand } from "./brand/tokens";

const WALK = createGaitSolver({ kind: "walk", thigh: 68, shin: 62, ground: 116, ankleY: 116 });

const WALK_OUT = 1.25;
const TURN_START = 1.8;
const TURN_END = 2.45;
const WALK_BACK_START = 2.45;
const TOTAL_SECONDS = 4;

function smooth(t: number): number {
  const x = Math.max(0, Math.min(1, t));
  return x * x * (3 - 2 * x);
}

export const InkLocomotionBenchmark: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const seconds = frame / fps;

  const firstWalk = Math.min(seconds, WALK_OUT) * WALK.speed;
  const secondWalk = Math.max(0, seconds - WALK_BACK_START) * WALK.speed;
  const desiredTravel = firstWalk - secondWalk;
  const internalTravel = firstWalk + secondWalk;

  const turnProgress = smooth((seconds - TURN_START) / (TURN_END - TURN_START));
  const facing = seconds < TURN_START ? 1 : seconds >= TURN_END ? -1 : 1 - 2 * turnProgress;

  // CharacterFigure accumulates positive gait distance. This parent transform
  // compensates for it and applies the intended signed stage trajectory.
  const wrapperX = desiredTravel - facing * internalTravel;
  const activeLabel =
    seconds < WALK_OUT ? "WALK" :
    seconds < TURN_START ? "STOP · SETTLE" :
    seconds < TURN_END ? "PIVOT" :
    "WALK · RETURN";

  return (
    <AbsoluteFill style={{ background: color("background_base"), color: color("text_primary"), overflow: "hidden" }}>
      <div style={{
        position: "absolute", inset: 0,
        background: "radial-gradient(ellipse at 50% 68%, rgba(223,19,119,0.12), transparent 46%), linear-gradient(180deg, #0b0b10 0%, #101018 100%)",
      }} />
      <div style={{ position: "absolute", top: 160, left: 96, right: 96 }}>
        <div style={{ color: color("accent_primary"), fontFamily: fontStack(brand.typography.text), fontSize: 25, fontWeight: 700, letterSpacing: 5 }}>
          LOOP LORE / INK MOTION
        </div>
        <div style={{ marginTop: 24, fontFamily: fontStack(brand.typography.display), fontSize: 62, lineHeight: 1.05, fontWeight: 700 }}>
          LOCOMOTION TEST
        </div>
        <div style={{ marginTop: 18, color: color("text_secondary"), fontFamily: fontStack(brand.typography.text), fontSize: 27 }}>
          Walk → stop → turn → return
        </div>
      </div>

      <div style={{ position: "absolute", left: 96, right: 96, bottom: 370, height: 2, background: "rgba(167,167,189,0.18)" }} />
      <div style={{ position: "absolute", left: 96, right: 96, bottom: 368, height: 3, background: "rgba(167,167,189,0.42)" }} />
      <div style={{ position: "absolute", left: 96, right: 96, bottom: 310, display: "flex", justifyContent: "space-between", color: color("text_secondary"), fontFamily: fontStack(brand.typography.text), fontSize: 22 }}>
        <span>START</span><span>TURN</span><span>RETURN</span>
      </div>

      <div style={{
        position: "absolute", width: 340, height: 420, left: 370, bottom: 370,
        transform: `translateX(${wrapperX}px) scaleX(${facing})`,
        transformOrigin: "center bottom",
      }}>
        <CharacterFigure
          seed="ink-locomotion-benchmark"
          style="stickman"
          archetype="figure"
          action="idle"
          actionTrack={[
            { at: 0, action: "walking", transition_seconds: 0.12 },
            { at: WALK_OUT / TOTAL_SECONDS, action: "idle", transition_seconds: 0.18 },
            { at: TURN_START / TOTAL_SECONDS, action: "turning", transition_seconds: 0.12 },
            { at: WALK_BACK_START / TOTAL_SECONDS, action: "walking", transition_seconds: 0.12 },
          ]}
          accented
          scale={1}
        />
      </div>

      <div style={{ position: "absolute", left: 96, right: 96, bottom: 160, display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <div style={{ color: color("text_secondary"), fontFamily: fontStack(brand.typography.text), fontSize: 24, letterSpacing: 3 }}>PHASE</div>
        <div style={{ color: color("accent_primary"), fontFamily: fontStack(brand.typography.display), fontSize: 32, fontWeight: 700 }}>{activeLabel}</div>
        <div style={{ color: color("text_secondary"), fontFamily: fontStack(brand.typography.text), fontSize: 24 }}>{seconds.toFixed(2)}s</div>
      </div>
      <div style={{ position: "absolute", left: 96, right: 96, bottom: 104, height: 5, borderRadius: 9, background: "rgba(167,167,189,0.18)" }}>
        <div style={{ width: `${interpolate(frame, [0, 120], [0, 100], { extrapolateRight: "clamp" })}%`, height: "100%", borderRadius: 9, background: color("accent_primary") }} />
      </div>
    </AbsoluteFill>
  );
};
