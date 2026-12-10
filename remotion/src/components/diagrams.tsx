import React from "react";
import { useCurrentFrame, useVideoConfig } from "remotion";
import { brand, color, fontStack } from "../brand/tokens";
import { staggered } from "../lib/motion";

const text = brand.typography;

export function roleColor(role: string): string {
  if (role === "primary") return color("accent_primary");
  if (role === "insight") return color("semantic_insight");
  if (role === "tension") return color("semantic_tension");
  return color("accent_secondary");
}

export const DiagramNode: React.FC<{
  label: string;
  role: string;
  progress: number;
  x: number;
  y: number;
}> = ({ label, role, progress, x, y }) => (
  <div
    style={{
      position: "absolute",
      left: x,
      top: y,
      transform: `translate(-50%, -50%) scale(${0.8 + progress * 0.2})`,
      opacity: progress,
      padding: "22px 34px",
      borderRadius: 18,
      background: color("surface_purple"),
      border: `2px solid ${roleColor(role)}`,
      boxShadow: `0 0 26px ${roleColor(role)}33`,
      fontFamily: fontStack(text.text),
      fontWeight: text.weights.label,
      fontSize: text.scale.body,
      color: color("text_primary"),
      textAlign: "center",
      maxWidth: 320,
    }}
  >
    {label}
  </div>
);

export const ConnectionLine: React.FC<{
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  progress: number;
  dashed?: boolean;
  accent?: string;
}> = ({ x1, y1, x2, y2, progress, dashed = false, accent }) => {
  const dx = x2 - x1;
  const dy = y2 - y1;
  const length = Math.sqrt(dx * dx + dy * dy);
  const angle = (Math.atan2(dy, dx) * 180) / Math.PI;
  return (
    <div
      style={{
        position: "absolute",
        left: x1,
        top: y1,
        width: length * progress,
        height: 3,
        transformOrigin: "0 50%",
        transform: `rotate(${angle}deg)`,
        background: accent ?? color("support_cyan"),
        boxShadow: `0 0 8px ${accent ?? color("support_cyan")}55`,
        borderTopStyle: dashed ? "dashed" : undefined,
        opacity: dashed ? 0.8 : 1,
        borderRadius: 2,
      }}
    />
  );
};

export type DiagramNodeData = { id: string; label: string; role: string };
export type DiagramEdgeData = { from_node: string; to_node: string; style: string };

export function radialLayout(count: number, radius: number): { x: number; y: number }[] {
  return Array.from({ length: count }, (_, index) => {
    const angle = (index / count) * Math.PI * 2 - Math.PI / 2;
    return { x: radius * Math.cos(angle), y: radius * Math.sin(angle) };
  });
}

export function flowLayout(count: number, width: number): { x: number; y: number }[] {
  return Array.from({ length: count }, (_, index) => ({
    x: count === 1 ? 0 : -width / 2 + (width / (count - 1)) * index,
    y: 0,
  }));
}

export function layeredLayout(count: number, width: number): { x: number; y: number }[] {
  const rows = 2;
  return Array.from({ length: count }, (_, index) => {
    const row = index % rows;
    const inRow = Math.ceil(count / rows);
    const position = Math.floor(index / rows);
    return {
      x: -width / 2 + (width / inRow) * position + (row === 1 ? width / (inRow * 2) : 0),
      y: row === 0 ? -140 : 140,
    };
  });
}

export const ConceptDiagram: React.FC<{
  nodes: DiagramNodeData[];
  edges: DiagramEdgeData[];
  layout: string;
}> = ({ nodes, edges, layout }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const positions =
    layout === "radial"
      ? radialLayout(nodes.length, 380)
      : layout === "layered"
        ? layeredLayout(nodes.length, 720)
        : flowLayout(nodes.length, 780);
  return (
    <div style={{ position: "relative", width: 1080, height: 900 }}>
      <div style={{ position: "absolute", left: 540, top: 450 }}>
        {edges.map((edge, index) => {
          const from = positions[nodes.findIndex((node) => node.id === edge.from_node)];
          const to = positions[nodes.findIndex((node) => node.id === edge.to_node)];
          if (!from || !to) return null;
          const progress = staggered(nodes.length + index, frame, fps);
          return (
            <ConnectionLine
              key={`${edge.from_node}-${edge.to_node}`}
              x1={from.x}
              y1={from.y}
              x2={to.x}
              y2={to.y}
              progress={progress}
              dashed={edge.style === "dashed"}
              accent={edge.style === "tension" ? color("semantic_tension") : undefined}
            />
          );
        })}
        {nodes.map((node, index) => {
          const position = positions[index];
          return (
            <DiagramNode
              key={node.id}
              label={node.label}
              role={node.role}
              progress={staggered(index, frame, fps)}
              x={position.x}
              y={position.y}
            />
          );
        })}
      </div>
    </div>
  );
};

export const CircularProcess: React.FC<{ steps: string[] }> = ({ steps }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const positions = radialLayout(steps.length, 330);
  const spin = (frame / fps) * 8;
  return (
    <div style={{ position: "relative", width: 1080, height: 860 }}>
      <div style={{ position: "absolute", left: 540, top: 430, transform: `rotate(${spin * 0.15}deg)` }}>
        {positions.map((position, index) => (
          <div
            key={index}
            style={{
              position: "absolute",
              left: position.x,
              top: position.y,
              transform: `translate(-50%, -50%) rotate(${-spin * 0.15}deg)`,
            }}
          >
            <div
              style={{
                opacity: staggered(index, frame, fps),
                padding: "18px 28px",
                borderRadius: 999,
                background: color("background_charcoal"),
                border: `2px solid ${color("accent_secondary")}`,
                fontFamily: fontStack(text.text),
                fontWeight: text.weights.label,
                fontSize: text.scale.body * 0.8,
                color: color("text_primary"),
                whiteSpace: "nowrap",
              }}
            >
              {steps[index]}
            </div>
          </div>
        ))}
        <div
          style={{
            position: "absolute",
            width: 640,
            height: 640,
            left: -320,
            top: -320,
            borderRadius: 320,
            border: `3px dashed ${color("support_cyan")}66`,
          }}
        />
      </div>
    </div>
  );
};

export const FeedbackLoop: React.FC<{ steps: string[] }> = ({ steps }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const positions = radialLayout(steps.length, 330);
  const tension = color("semantic_tension");
  return (
    <div style={{ position: "relative", width: 1080, height: 860 }}>
      <div style={{ position: "absolute", left: 540, top: 430 }}>
        {positions.map((position, index) => {
          const next = positions[(index + 1) % steps.length];
          const edgeProgress = staggered(steps.length + index, frame, fps);
          return (
            <ConnectionLine
              key={index}
              x1={position.x}
              y1={position.y}
              x2={next.x}
              y2={next.y}
              progress={edgeProgress}
              accent={tension}
            />
          );
        })}
        {positions.map((position, index) => (
          <div
            key={index}
            style={{
              position: "absolute",
              left: position.x,
              top: position.y,
              transform: "translate(-50%, -50%)",
              opacity: staggered(index, frame, fps),
              padding: "16px 26px",
              borderRadius: 16,
              background: color("surface_purple"),
              border: `2px solid ${tension}`,
              fontFamily: fontStack(text.text),
              fontWeight: text.weights.label,
              fontSize: text.scale.body * 0.78,
              color: color("text_primary"),
              whiteSpace: "nowrap",
            }}
          >
            {steps[index]}
          </div>
        ))}
      </div>
    </div>
  );
};
