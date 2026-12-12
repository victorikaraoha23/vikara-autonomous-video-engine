import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { ensureBrandFonts } from "./brand/fonts";
import { brand, fontStack } from "./brand/tokens";
import { entranceProgress, exitProgress, seededFloats } from "./lib/motion";
import {
  StickInk,
  quadPath,
  springPop,
  stickSkeleton,
  toWorld,
  type CharacterAction,
  type CharacterPose,
  type StickSkeleton,
} from "./components/characters";

const INK = "#232323";
const PAPER = "#F5EFE2";
const SKY_TOP = "#DDEEF2";
const EARTH = "#D9C39A";
const HILL = "#A9BF7E";
const TREE = "#8FA86E";
const HIDE = "#8B5E3C";
const ACCENT_YELLOW = "#F2C94C";
const FIRE = "#E8985A";
const RIVER = "#9EC9D8";
const ROCK = "#A98D6C";
const ROCK_EDGE = "#8A7358";
const SNOW = "#FFFFFF";

const CAPTION_BAND = 380;

export type DocumentaryFigureProps = {
  action: string;
  pose: string;
  garment: string;
};

export type DocumentarySceneProps = {
  scene: Record<string, unknown> & {
    scene_id: string;
    type: string;
    duration_seconds: number;
    keyword_label: string;
    environment: string;
    figures: DocumentaryFigureProps[];
    props: string[];
    label?: string | null;
    shot?: Record<string, unknown>;
  };
  fps: number;
  width: number;
  height: number;
};

const FIGURE_ACTIONS: CharacterAction[] = [
  "idle", "walking", "running", "hesitating", "reaching",
  "turning", "pointing", "presenting", "thinking", "celebrating",
];

const POSES: string[] = ["standing", "sitting", "hunched"];

function clamp(v: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, v));
}

function px(n: number): number {
  return Math.round(n * 100) / 100;
}

function asAction(value: unknown): CharacterAction {
  const name = String(value ?? "idle");
  return FIGURE_ACTIONS.includes(name as CharacterAction) ? (name as CharacterAction) : "idle";
}

function asPose(value: unknown): string {
  const name = String(value ?? "standing");
  return POSES.includes(name) ? name : "standing";
}

function stageXs(count: number, width: number): number[] {
  if (count <= 1) return [width * 0.5];
  const spacing = count === 2 ? 0.26 : Math.min(0.22, 0.56 / (count - 1));
  return Array.from({ length: count }, (_, i) => width * (0.5 + (i - (count - 1) / 2) * spacing));
}

function figureScale(count: number): number {
  return clamp(2.55 - 0.17 * (count - 1), 1.7, 2.55);
}

function shotZoom(shot: Record<string, unknown> | undefined): number {
  const shotType = String(shot?.shot_type ?? "medium");
  if (shotType === "close_up") return 1.18;
  if (shotType === "wide") return 0.92;
  if (shotType === "extreme_wide") return 0.86;
  return 1;
}

function garmentPath(sk: StickSkeleton, k: number): string {
  const shoulderY = sk.neck.y + 10 * k;
  const sl = { x: sk.neck.x - 16 * k, y: shoulderY };
  const sr = { x: sk.neck.x + 16 * k, y: shoulderY };
  const hl = { x: sk.hip.x - 36 * k, y: sk.hip.y + 6 * k };
  const hr = { x: sk.hip.x + 36 * k, y: sk.hip.y + 6 * k };
  const hemMid = { x: sk.hip.x, y: sk.hip.y + 14 * k };
  return [
    `M ${px(sl.x)} ${px(sl.y)}`,
    `L ${px(sr.x)} ${px(sr.y)}`,
    `Q ${px(hr.x)} ${px(hr.y - 8 * k)} ${px(hr.x)} ${px(hr.y)}`,
    `Q ${px(hemMid.x)} ${px(hemMid.y)} ${px(hl.x)} ${px(hl.y)}`,
    "Z",
  ].join(" ");
}

const DocumentaryFigureLayer: React.FC<{
  figure: DocumentaryFigureProps;
  sk: StickSkeleton;
  k: number;
}> = ({ figure, sk, k }) => {
  const hose = 8 * k;
  const hasGarment = figure.garment === "hide";
  return (
    <g>
      <StickInk
        skeleton={sk}
        stroke={INK}
        headFill={PAPER}
        hose={hose}
        shadowColor={INK}
        shadowOpacity={0.08}
      />
      {hasGarment ? (
        <path d={garmentPath(sk, k)} fill={HIDE} stroke={INK} strokeWidth={hose} strokeLinejoin="round" />
      ) : null}
      {hasGarment
        ? sk.arms.map((a) => (
            <path
              key={`garm-arm-${a.side}`}
              d={quadPath(a.s, a.e, a.h)}
              fill="none"
              stroke={INK}
              strokeWidth={hose}
              strokeLinecap="round"
            />
          ))
        : null}
      {hasGarment ? (
        <circle
          cx={sk.headC.x}
          cy={sk.headC.y}
          r={sk.headR}
          fill={PAPER}
          stroke={INK}
          strokeWidth={hose}
        />
      ) : null}
    </g>
  );
};

const GrassTuft: React.FC<{ x: number; y: number; s: number }> = ({ x, y, s }) => (
  <path
    d={`M ${px(x - 8 * s)} ${px(y)} Q ${px(x - 10 * s)} ${px(y - 16 * s)} ${px(x - 4 * s)} ${px(y - 22 * s)} M ${px(x)} ${px(y)} Q ${px(x)} ${px(y - 20 * s)} ${px(x + 2 * s)} ${px(y - 26 * s)} M ${px(x + 8 * s)} ${px(y)} Q ${px(x + 10 * s)} ${px(y - 14 * s)} ${px(x + 6 * s)} ${px(y - 20 * s)}`}
    fill="none"
    stroke={TREE}
    strokeWidth={5}
    strokeLinecap="round"
  />
);

const Tree: React.FC<{ x: number; y: number; s: number; bare: boolean }> = ({ x, y, s, bare }) => (
  <g>
    <path
      d={`M ${px(x)} ${px(y)} L ${px(x)} ${px(y - 90 * s)}`}
      stroke={bare ? INK : "#7A5233"}
      strokeWidth={9 * s}
      strokeLinecap="round"
    />
    {bare ? (
      <g stroke={INK} strokeWidth={5 * s} strokeLinecap="round" fill="none">
        <path d={`M ${px(x)} ${px(y - 60 * s)} L ${px(x - 26 * s)} ${px(y - 88 * s)}`} />
        <path d={`M ${px(x)} ${px(y - 70 * s)} L ${px(x + 24 * s)} ${px(y - 100 * s)}`} />
        <path d={`M ${px(x)} ${px(y - 84 * s)} L ${px(x - 14 * s)} ${px(y - 108 * s)}`} />
      </g>
    ) : (
      <g fill={TREE}>
        <circle cx={x} cy={y - 118 * s} r={44 * s} />
        <circle cx={x - 30 * s} cy={y - 96 * s} r={32 * s} />
        <circle cx={x + 30 * s} cy={y - 96 * s} r={32 * s} />
      </g>
    )}
  </g>
);

const Fire: React.FC<{ x: number; y: number; s: number; flicker: number }> = ({ x, y, s, flicker }) => (
  <g>
    <path
      d={`M ${px(x - 16 * s)} ${px(y)} L ${px(x + 16 * s)} ${px(y)}`}
      stroke="#7A5233"
      strokeWidth={9 * s}
      strokeLinecap="round"
    />
    <g transform={`translate(${px(x)} ${px(y)}) scale(1 ${px(flicker)})`}>
      <path
        d={`M ${px(-14 * s)} 0 Q ${px(-16 * s)} ${px(-26 * s)} 0 ${px(-46 * s)} Q ${px(16 * s)} ${px(-26 * s)} ${px(14 * s)} 0 Z`}
        fill={FIRE}
      />
      <path
        d={`M ${px(-7 * s)} 0 Q ${px(-8 * s)} ${px(-12 * s)} 0 ${px(-24 * s)} Q ${px(8 * s)} ${px(-12 * s)} ${px(7 * s)} 0 Z`}
        fill={ACCENT_YELLOW}
      />
    </g>
  </g>
);

const Tent: React.FC<{ x: number; y: number; s: number }> = ({ x, y, s }) => (
  <g>
    <path
      d={`M ${px(x - 80 * s)} ${px(y)} L ${px(x)} ${px(y - 120 * s)} L ${px(x + 80 * s)} ${px(y)} Z`}
      fill={HIDE}
      stroke={INK}
      strokeWidth={7}
      strokeLinejoin="round"
    />
    <path
      d={`M ${px(x - 22 * s)} ${px(y)} L ${px(x)} ${px(y - 58 * s)} L ${px(x + 22 * s)} ${px(y)} Z`}
      fill={PAPER}
      stroke={INK}
      strokeWidth={6}
      strokeLinejoin="round"
    />
  </g>
);

const Basket: React.FC<{ x: number; y: number; s: number }> = ({ x, y, s }) => (
  <g>
    <path
      d={`M ${px(x - 26 * s)} ${px(y - 34 * s)} L ${px(x - 18 * s)} ${px(y)} L ${px(x + 18 * s)} ${px(y)} L ${px(x + 26 * s)} ${px(y - 34 * s)} Z`}
      fill="#C9A66B"
      stroke={INK}
      strokeWidth={6}
      strokeLinejoin="round"
    />
    <path
      d={`M ${px(x - 24 * s)} ${px(y - 22 * s)} L ${px(x + 24 * s)} ${px(y - 22 * s)} M ${px(x - 21 * s)} ${px(y - 11 * s)} L ${px(x + 21 * s)} ${px(y - 11 * s)}`}
      stroke={INK}
      strokeWidth={4}
    />
  </g>
);

const Rock: React.FC<{ x: number; y: number; s: number }> = ({ x, y, s }) => (
  <path
    d={`M ${px(x - 34 * s)} ${px(y)} Q ${px(x - 38 * s)} ${px(y - 30 * s)} ${px(x - 8 * s)} ${px(y - 36 * s)} Q ${px(x + 26 * s)} ${px(y - 40 * s)} ${px(x + 34 * s)} ${px(y - 8 * s)} Q ${px(x + 30 * s)} ${px(y)} ${px(x)} ${px(y)} Z`}
    fill={ROCK}
    stroke={INK}
    strokeWidth={6}
  />
);

const Spear: React.FC<{ x: number; y: number; s: number }> = ({ x, y, s }) => (
  <g>
    <path
      d={`M ${px(x - 40 * s)} ${px(y)} L ${px(x + 30 * s)} ${px(y - 110 * s)}`}
      stroke="#7A5233"
      strokeWidth={8 * s}
      strokeLinecap="round"
    />
    <path
      d={`M ${px(x + 30 * s)} ${px(y - 110 * s)} L ${px(x + 44 * s)} ${px(y - 134 * s)} L ${px(x + 18 * s)} ${px(y - 122 * s)} Z`}
      fill={INK}
    />
  </g>
);

const Cloud: React.FC<{ x: number; y: number; s: number }> = ({ x, y, s }) => (
  <g fill="#FFFFFF" opacity={0.9}>
    <ellipse cx={x} cy={y} rx={64 * s} ry={22 * s} />
    <ellipse cx={x - 34 * s} cy={y + 6 * s} rx={40 * s} ry={16 * s} />
    <ellipse cx={x + 38 * s} cy={y + 6 * s} rx={44 * s} ry={17 * s} />
  </g>
);

const Environment: React.FC<{
  environment: string;
  W: number;
  H: number;
  horizonY: number;
  groundY: number;
  frame: number;
  seed: string;
}> = ({ environment, W, H, horizonY, groundY, frame, seed }) => {
  const rand = seededFloats(`${seed}-env`, 12);
  const bandTop = horizonY;
  const bandBottom = H - CAPTION_BAND;

  if (environment === "cave") {
    return (
      <g>
        <path
          d={`M 0 ${H} L 0 ${px(horizonY - 320)} Q ${px(W * 0.16)} ${px(horizonY - 420)} ${px(W * 0.34)} ${px(horizonY - 180)} L ${px(W * 0.34)} ${px(bandBottom)} L 0 ${px(bandBottom)} Z`}
          fill={ROCK}
          stroke={ROCK_EDGE}
          strokeWidth={10}
        />
        <path
          d={`M ${W} ${H} L ${W} ${px(horizonY - 320)} Q ${px(W * 0.84)} ${px(horizonY - 420)} ${px(W * 0.66)} ${px(horizonY - 180)} L ${px(W * 0.66)} ${px(bandBottom)} L ${W} ${px(bandBottom)} Z`}
          fill={ROCK}
          stroke={ROCK_EDGE}
          strokeWidth={10}
        />
        <path
          d={`M ${px(W * 0.34)} ${px(horizonY - 180)} Q ${px(W * 0.5)} ${px(horizonY - 260)} ${px(W * 0.66)} ${px(horizonY - 180)}`}
          fill="none"
          stroke={INK}
          strokeWidth={12}
          opacity={0.7}
        />
        {rand.slice(0, 4).map((r, i) => (
          <ellipse
            key={`stone-${i}`}
            cx={W * (i < 2 ? 0.1 + r * 0.14 : 0.76 + r * 0.14)}
            cy={bandTop + 80 + r * (bandBottom - bandTop - 160)}
            rx={26 + r * 30}
            ry={16 + r * 14}
            fill={ROCK_EDGE}
            opacity={0.5}
          />
        ))}
      </g>
    );
  }

  if (environment === "river") {
    const flow = (frame * 1.1) % 80;
    return (
      <g>
        <rect x={0} y={px(horizonY + 60)} width={W} height={px(150)} fill={RIVER} />
        {[0, 1, 2, 3].map((row) => (
          <path
            key={`wave-${row}`}
            d={`M ${px(-80 + flow * (row % 2 === 0 ? 1 : -0.6))} ${px(horizonY + 90 + row * 36)} q 40 -14 80 0 q 40 14 80 0 q 40 -14 80 0 q 40 14 80 0 q 40 -14 80 0 q 40 14 80 0 q 40 -14 80 0 q 40 14 80 0 q 40 -14 80 0 q 40 14 80 0 q 40 -14 80 0 q 40 14 80 0 q 40 -14 80 0 q 40 14 80 0 q 40 -14 80 0 q 40 14 80 0`}
            fill="none"
            stroke={INK}
            strokeWidth={4}
            opacity={0.35}
          />
        ))}
        <GrassTuft x={W * (0.08 + rand[0] * 0.1)} y={bandBottom - 10} s={1.2} />
        <GrassTuft x={W * (0.84 + rand[1] * 0.1)} y={bandBottom - 10} s={1.2} />
      </g>
    );
  }

  if (environment === "winter") {
    const flakes = seededFloats(`${seed}-snow`, 36);
    return (
      <g>
        {rand.slice(0, 4).map((r, i) => (
          <ellipse
            key={`patch-${i}`}
            cx={W * (0.1 + r * 0.8)}
            cy={bandTop + 40 + rand[i + 4] * (bandBottom - bandTop - 120)}
            rx={70 + r * 60}
            ry={18 + r * 8}
            fill={SNOW}
          />
        ))}
        <Tree x={W * 0.12} y={bandTop + 140} s={1.1} bare />
        <Tree x={W * 0.88} y={bandTop + 110} s={0.85} bare />
        {flakes.map((r, i) => {
          const speed = 1.6 + r * 1.8;
          const y = ((r * H + frame * speed) % (bandBottom + 60)) - 30;
          const x = (r * W + Math.sin((frame + i * 40) / 40) * 26 + W) % W;
          return (
            <circle
              key={`flake-${i}`}
              cx={px(x)}
              cy={px(y)}
              r={6}
              fill={SNOW}
              stroke="#8FA8B8"
              strokeWidth={2.5}
              opacity={0.95}
            />
          );
        })}
      </g>
    );
  }

  if (environment === "forest") {
    return (
      <g>
        {rand.slice(0, 5).map((r, i) => (
          <Tree
            key={`tree-${i}`}
            x={W * (0.07 + r * 0.86)}
            y={bandTop + 70 + rand[i + 5] * 150}
            s={0.9 + r * 0.7}
            bare={false}
          />
        ))}
        <GrassTuft x={W * 0.2} y={bandBottom - 20} s={1.3} />
        <GrassTuft x={W * 0.78} y={bandBottom - 20} s={1.3} />
      </g>
    );
  }

  if (environment === "camp") {
    return (
      <g>
        <Tree x={W * 0.88} y={bandTop + 120} s={0.95} bare={false} />
        <GrassTuft x={W * 0.14} y={bandBottom - 20} s={1.3} />
      </g>
    );
  }

  return (
    <g>
      {rand.slice(0, 6).map((r, i) => (
        <GrassTuft
          key={`tuft-${i}`}
          x={W * (0.06 + r * 0.88)}
          y={bandTop + 60 + rand[i + 6] * (bandBottom - bandTop - 120)}
          s={0.9 + r * 0.7}
        />
      ))}
    </g>
  );
};

const ScenePropsLayer: React.FC<{
  props: string[];
  W: number;
  groundY: number;
  frame: number;
  seed: string;
  figureXs: number[];
}> = ({ props, W, groundY, frame, seed, figureXs }) => {
  const rand = seededFloats(`${seed}-props`, 8);
  return (
    <g>
      {props.map((prop, i) => {
        const slot = (i % 2 === 0 ? 0.14 : 0.86) + (rand[i] - 0.5) * 0.12;
        const x = W * clamp(slot, 0.08, 0.92);
        const y = groundY - 4;
        const s = 0.9 + rand[i + 4] * 0.4;
        const far = figureXs.every((fx) => Math.abs(fx - x) > 90);
        if (!far) return null;
        if (prop === "fire") {
          const flicker = 1 + 0.09 * Math.sin(frame * 0.35 + i * 2.1) + 0.05 * Math.sin(frame * 0.9);
          return <Fire key={`prop-${i}`} x={x} y={y} s={s} flicker={flicker} />;
        }
        if (prop === "tent") return <Tent key={`prop-${i}`} x={x} y={y} s={s} />;
        if (prop === "basket") return <Basket key={`prop-${i}`} x={x} y={y} s={s} />;
        if (prop === "rock") return <Rock key={`prop-${i}`} x={x} y={y} s={s} />;
        if (prop === "tree") return <Tree key={`prop-${i}`} x={x} y={y} s={s * 0.8} bare={false} />;
        if (prop === "spear") return <Spear key={`prop-${i}`} x={x} y={y} s={s} />;
        return null;
      })}
    </g>
  );
};

const KeywordLabel: React.FC<{
  label: string;
  sublabel: string | null;
  W: number;
}> = ({ label, sublabel, W }) => {
  const text = label.toUpperCase();
  const fontSize = 74;
  const x = 92;
  const y = 236;
  const approxWidth = text.length * fontSize * 0.62;
  const underlineWidth = clamp(approxWidth, 120, W - 2 * x);
  return (
    <g>
      <rect x={x - 8} y={y - fontSize + 8} width={px(Math.min(190, underlineWidth))} height={30} fill={ACCENT_YELLOW} opacity={0.85} transform={`rotate(-1.5 ${x} ${y})`} />
      <text
        x={x}
        y={y}
        fontFamily={fontStack(brand.typography.display)}
        fontWeight={800}
        fontSize={fontSize}
        fill={INK}
        style={{ letterSpacing: 2 }}
      >
        {text}
      </text>
      <rect x={x} y={y + 22} width={px(underlineWidth)} height={7} fill={INK} />
      {sublabel ? (
        <text
          x={x}
          y={y + 86}
          fontFamily={fontStack(brand.typography.text)}
          fontWeight={600}
          fontSize={40}
          fill={INK}
          opacity={0.75}
        >
          {sublabel}
        </text>
      ) : null}
    </g>
  );
};

export const DocumentaryScene: React.FC<DocumentarySceneProps> = ({ scene }) => {
  ensureBrandFonts();
  const frame = useCurrentFrame();
  const { durationInFrames, fps, width: W, height: H } = useVideoConfig();

  const environment = String(scene.environment ?? "field");
  const figures = (scene.figures ?? []).slice(0, 5);
  const keyword = String(scene.keyword_label ?? "");
  const horizonY = Math.round(H * 0.62);
  const groundY = H - 470;

  const fade = Math.min(
    entranceProgress(frame, fps),
    exitProgress(frame, durationInFrames, fps),
  );
  const push = 1 + 0.04 * (frame / Math.max(1, durationInFrames));
  const zoom = push * shotZoom(scene.shot);

  const xs = stageXs(figures.length, W);
  const baseScale = figureScale(figures.length);
  const rand = seededFloats(`${scene.scene_id}-figs`, 6);

  const skeletons = figures.map((figure, i) => {
    const delay = i * 3 + 2;
    const pop = springPop((frame - delay) / (fps * 0.55));
    const k = baseScale * Math.max(0.001, pop);
    const sk = stickSkeleton({
      action: asAction(figure.action),
      pose: asPose(figure.pose) as CharacterPose,
      frame,
      fps,
      phase: rand[i] * Math.PI * 2,
      progress: 1,
      entrance: 1,
    });
    return { sk: toWorld(sk, xs[i], groundY, k), k, figure };
  });

  const cloudRand = seededFloats(`${scene.scene_id}-clouds`, 4);

  return (
    <AbsoluteFill style={{ background: PAPER }}>
      <AbsoluteFill
        style={{
          opacity: fade,
          transform: `scale(${px(zoom)})`,
          transformOrigin: "50% 55%",
        }}
      >
        <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`}>
          <defs>
            <linearGradient id={`sky-${scene.scene_id}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={SKY_TOP} />
              <stop offset="100%" stopColor={PAPER} />
            </linearGradient>
          </defs>
          <rect x={0} y={0} width={W} height={horizonY} fill={`url(#sky-${scene.scene_id})`} />
          {cloudRand.slice(0, 3).map((r, i) => {
            const drift = ((r * W + frame * (0.18 + r * 0.2)) % (W + 360)) - 180;
            return (
              <Cloud
                key={`cloud-${i}`}
                x={drift}
                y={horizonY * (0.22 + r * 0.4)}
                s={0.8 + r * 0.7}
              />
            );
          })}
          <path
            d={`M 0 ${px(horizonY)} Q ${px(W * 0.25)} ${px(horizonY - 70)} ${px(W * 0.5)} ${px(horizonY - 24)} Q ${px(W * 0.75)} ${px(horizonY + 16)} ${W} ${px(horizonY - 40)} L ${W} ${px(horizonY + 30)} L 0 ${px(horizonY + 30)} Z`}
            fill={HILL}
            opacity={0.7}
          />
          <rect x={0} y={px(horizonY)} width={W} height={H - horizonY} fill={EARTH} />
          <Environment
            environment={environment}
            W={W}
            H={H}
            horizonY={horizonY}
            groundY={groundY}
            frame={frame}
            seed={scene.scene_id}
          />
          <ScenePropsLayer
            props={scene.props ?? []}
            W={W}
            groundY={groundY}
            frame={frame}
            seed={scene.scene_id}
            figureXs={xs}
          />
          {skeletons.map(({ sk, k, figure }, i) => (
            <DocumentaryFigureLayer key={`fig-${i}`} figure={figure} sk={sk} k={k} />
          ))}
          <KeywordLabel label={keyword} sublabel={scene.label ?? null} W={W} />
        </svg>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

export default DocumentaryScene;
