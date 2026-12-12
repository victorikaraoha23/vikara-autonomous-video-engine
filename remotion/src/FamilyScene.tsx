import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { ensureBrandFonts } from "./brand/fonts";
import { brand, color, fontStack } from "./brand/tokens";
import { AtmosphericBackground } from "./components/backgrounds";
import { BrandMark, CaptionBlock, FadeThrough, SafeAreaFrame, SceneProgress } from "./components/brand-elements";
import { CircularProcess, ConceptDiagram, FeedbackLoop } from "./components/diagrams";
import { ComparisonPanel, InsightPanel, MetricCard, ScaleComparison, StepSequence } from "./components/infographics";
import { AbstractOrbit, FloatingParticles, GeometricShapes, LayeredWaves, LightRays, NeuralNetwork } from "./components/atmosphere";
import { CameraMove, DepthBackdrop, DirectedCamera } from "./components/camera";
import { BackgroundActionLayer, LightingOverlay } from "./components/lighting";
import { colorTreatmentFilter, framingTransform, resolveShotExecution, type ShotExecution } from "./lib/shotContract";
import type { ShotPlan } from "./lib/shotPlan";
import { CharacterFigure, GroundLine, SceneProp, SpeechBubble, StickEnsemble, type CharacterAction, type CharacterActionCue, type CharacterArchetype, type CharacterPose, type CharacterPropInteraction, type CharacterStyle, type StickMember } from "./components/characters";
import { EnvironmentView, type EnvironmentKind, type EnvironmentMotion } from "./components/environments";
import { SceneTransition, type TransitionName } from "./components/transitions";
import { GsapReveal } from "./components/choreography";
import { CinematicTitle, KineticText, PullQuote } from "./components/typography";
import { entranceProgress, exitProgress } from "./lib/motion";

export type FamilySceneProps = {
  scene: Record<string, unknown> & {
    scene_id: string;
    type: string;
    duration_seconds: number;
    transition_in: string;
    transition_out: string;
  };
  fps: number;
  width: number;
  height: number;
};

function ScenePropAnchor({
  visible,
  sceneId,
  prop,
}: {
  visible: boolean;
  sceneId: string;
  prop: "door" | "clock" | "mirror";
}) {
  if (!visible) return null;
  return <SceneProp kind={prop} seed={`${sceneId}-prop`} />;
}

function Motif({ motif }: { motif: string }) {
  if (motif === "waves") return <LayeredWaves />;
  if (motif === "orbit") return <AbstractOrbit />;
  if (motif === "light_rays") return <LightRays />;
  if (motif === "geometric") return <GeometricShapes />;
  if (motif === "network") return <NeuralNetwork seed={motif} />;
  return <FloatingParticles />;
}

function FamilyBody({
  scene,
  shotExecution,
}: {
  scene: FamilySceneProps["scene"];
  shotExecution: ShotExecution;
}) {
  const frame = useCurrentFrame();
  const { durationInFrames, fps } = useVideoConfig();
  const settle = Math.min(entranceProgress(frame, fps), exitProgress(frame, durationInFrames, fps));
  const titleStyle = {
    fontFamily: fontStack(brand.typography.display),
    fontWeight: brand.typography.weights.heading,
    fontSize: brand.typography.scale.title,
    lineHeight: brand.typography.line_heights.title,
    color: color("text_primary"),
    textAlign: "center" as const,
    marginBottom: 48,
    opacity: settle,
  };
  const labelStyle = {
    fontFamily: fontStack(brand.typography.text),
    fontWeight: brand.typography.weights.label,
    fontSize: brand.typography.scale.label,
    color: color("text_secondary"),
    textAlign: "center" as const,
    marginTop: 40,
    opacity: settle,
  };

  switch (scene.type) {
    case "cinematic_hook":
      return (
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", padding: 90 }}>
          <Motif motif={String(scene.motif ?? "particles")} />
          <div style={{ zIndex: 2, textAlign: "center" }}>
            <CinematicTitle text={String(scene.headline)} />
            {scene.kicker ? (
              <div style={{ ...labelStyle, marginTop: 34 }}>{String(scene.kicker)}</div>
            ) : null}
          </div>
        </AbsoluteFill>
      );
    case "kinetic_type":
      return (
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", padding: 90 }}>
          {scene.motif === "waves" ? <LayeredWaves /> : scene.motif === "orbit" ? <AbstractOrbit /> : null}
          <div style={{ zIndex: 2, width: "100%", display: "flex", justifyContent: "center" }}>
            <KineticText phrase={String(scene.phrase)} emphasis={(scene.emphasis as string[]) ?? []} />
          </div>
        </AbsoluteFill>
      );
    case "concept_diagram":
      return (
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
          {scene.title ? <div style={{ ...titleStyle, position: "absolute", top: brand.composition.safe_area.top + 30 }}>{String(scene.title)}</div> : null}
          <ConceptDiagram
            nodes={scene.nodes as never}
            edges={scene.edges as never}
            layout={String(scene.layout)}
          />
        </AbsoluteFill>
      );
    case "process_flow":
      return (
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", padding: 80 }}>
          {scene.title ? <div style={titleStyle}>{String(scene.title)}</div> : null}
          {scene.loop ? (
            <FeedbackLoop steps={scene.steps as string[]} />
          ) : (
            <div style={{ width: "100%", display: "flex", justifyContent: "center" }}>
              <div style={{ width: "100%", maxWidth: 860 }}>
                <StepSequence steps={scene.steps as string[]} />
              </div>
            </div>
          )}
        </AbsoluteFill>
      );
    case "comparison":
      return (
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", padding: 70 }}>
          <div style={{ width: "100%" }}>
            {scene.title ? <div style={titleStyle}>{String(scene.title)}</div> : null}
            <div style={{ display: "flex", gap: 34 }}>
              <ComparisonPanel
                label={String((scene.left as Record<string, unknown>).label)}
                points={((scene.left as Record<string, unknown>).points as string[]) ?? []}
                accent={color("accent_primary")}
                index={0}
              />
              <ComparisonPanel
                label={String((scene.right as Record<string, unknown>).label)}
                points={((scene.right as Record<string, unknown>).points as string[]) ?? []}
                accent={color("support_cyan")}
                index={2}
              />
            </div>
            {scene.verdict ? <div style={labelStyle}>{String(scene.verdict)}</div> : null}
          </div>
        </AbsoluteFill>
      );
    case "quote_insight":
      return (
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", padding: 90 }}>
          <FloatingParticles seed="quote" count={14} />
          <div style={{ zIndex: 2, width: "100%", display: "flex", justifyContent: "center" }}>
            {scene.kind === "quote" ? (
              <PullQuote quote={String(scene.quote)} attribution={scene.attribution as string | undefined} />
            ) : (
              <div style={{ width: "100%" }}>
                <InsightPanel quote={String(scene.quote)} attribution={scene.attribution as string | null} />
              </div>
            )}
          </div>
        </AbsoluteFill>
      );
    case "atmospheric_metaphor":
      return (
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
          <Motif motif={String(scene.motif ?? "waves")} />
          <div style={{ zIndex: 2, padding: "0 100px", textAlign: "center" }}>
            <CinematicTitle text={String(scene.label)} size={brand.typography.scale.heading} />
          </div>
        </AbsoluteFill>
      );
    case "character_scene": {
      const character = (scene.character ?? {}) as Record<string, string>;
      const ensemble = Array.isArray(scene.characters)
        ? (scene.characters as Record<string, unknown>[]).slice(0, 3)
        : [];
      const declaredAction = String(character.action ?? "idle");
      const characterAction =
        declaredAction === "idle" && shotExecution.subjectAction !== "idle"
          ? shotExecution.subjectAction
          : declaredAction;
      const environment = scene.environment as Record<string, unknown> | null;
      const environmentMotion =
        environment && String(environment.motion ?? "static") === "static" && shotExecution.environmentAction !== "static"
          ? shotExecution.environmentAction
          : String(environment?.motion ?? "static");
      const prop = String(scene.prop ?? "none");
      return (
        <AbsoluteFill>
          {environment ? (
            <EnvironmentView
              kind={String(environment.kind) as EnvironmentKind}
              motion={environmentMotion as EnvironmentMotion}
              intensity={typeof environment.intensity === "number" ? environment.intensity : 0.5}
              seed={`${scene.scene_id}-environment`}
            />
          ) : null}
          <GsapReveal delayFrames={6} rise={30}>
            <ScenePropAnchor visible={prop !== "none"} sceneId={String(scene.scene_id)} prop={prop as "door" | "clock" | "mirror"} />
          </GsapReveal>
          {scene.speech_bubble ? (
            <GsapReveal delayFrames={12} rise={16} style={{ alignItems: "center" }}>
              <div style={{ position: "absolute", top: brand.composition.safe_area.top + 340, left: 80, right: 80, display: "flex", justifyContent: "center" }}>
                <SpeechBubble text={String(scene.speech_bubble)} delayFrames={10} />
              </div>
            </GsapReveal>
          ) : null}
          {ensemble.length > 0 &&
          ensemble.every((member) => String(member.style ?? character.style ?? "flat_cartoon") === "stickman") ? (
            <AbsoluteFill>
              <StickEnsemble
                members={ensemble.map((member, index) => {
                  const memberAction = String(member.action ?? "idle");
                  const resolved =
                    memberAction === "idle" && shotExecution.subjectAction !== "idle"
                      ? shotExecution.subjectAction
                      : memberAction;
                  return {
                    seed: `${String(scene.scene_id)}-character-${index}`,
                    action: resolved as CharacterAction,
                    pose: String(member.pose ?? "standing") as CharacterPose,
                    actionTrack: (member.action_track as CharacterActionCue[] | undefined) ?? [],
                    accented: member.accented === true,
                    stagePosition: String(member.stage_position ?? "center") as StickMember["stagePosition"],
                  };
                })}
                systemLine={scene.system_line === true}
                joinedHands={scene.joined_hands === true}
                accentPulse={scene.accent_pulse === true}
              />
            </AbsoluteFill>
          ) : null}
          <GsapReveal delayFrames={3} rise={36}>
          {ensemble.length > 0 &&
          ensemble.every((member) => String(member.style ?? character.style ?? "flat_cartoon") === "stickman") ? null : ensemble.length > 0 ? (
            <AbsoluteFill
              style={{
                alignItems: "flex-end",
                justifyContent: "flex-end",
                paddingBottom: 150,
              }}
            >
              {ensemble.map((member, index) => {
                const position = String(member.stage_position ?? "center");
                const memberAction = String(member.action ?? "idle");
                const resolved =
                  memberAction === "idle" && shotExecution.subjectAction !== "idle"
                    ? shotExecution.subjectAction
                    : memberAction;
                return (
                  <div
                    key={`${scene.scene_id}-character-${index}`}
                    style={{
                      position: "absolute",
                      bottom: 0,
                      left: position === "left" ? "6%" : position === "right" ? undefined : "50%",
                      right: position === "right" ? "6%" : undefined,
                      transform: position === "center" ? "translateX(-50%)" : undefined,
                    }}
                  >
                    <CharacterFigure
                      seed={`${String(scene.scene_id)}-character-${index}`}
                      archetype={String(member.archetype ?? "figure") as CharacterArchetype}
                      style={String(member.style ?? character.style ?? "flat_cartoon") as CharacterStyle}
                      pose={String(member.pose ?? "standing") as CharacterPose}
                      action={resolved as CharacterAction}
                      actionTrack={(member.action_track as CharacterActionCue[] | undefined) ?? []}
                      accentRole={(member.accent_role ?? "accent_primary") as never}
                      scale={ensemble.length > 2 ? 0.72 : 0.85}
                    />
                  </div>
                );
              })}
            </AbsoluteFill>
          ) : (
            <AbsoluteFill
              style={{
                alignItems: "center",
                justifyContent: "flex-end",
                paddingBottom: 150,
              }}
            >
              <CharacterFigure
                seed={String(scene.scene_id)}
                archetype={String(character.archetype ?? "figure") as CharacterArchetype}
                style={String(character.style ?? "flat_cartoon") as CharacterStyle}
                pose={String(character.pose ?? "standing") as CharacterPose}
                action={characterAction as CharacterAction}
                actionTrack={(character.action_track as unknown as CharacterActionCue[] | undefined) ?? []}
                propInteraction={character.prop_interaction as unknown as CharacterPropInteraction | undefined}
                accentRole={(character.accent_role ?? "accent_primary") as never}
                accented={(character.accented as unknown) === true}
              />
            </AbsoluteFill>
          )}
          </GsapReveal>
          {ensemble.length === 0 && String(character.style ?? "flat_cartoon") === "stickman" && scene.system_line === true ? (
            <GroundLine accentPulse={scene.accent_pulse === true} />
          ) : null}
          {scene.label ? (
            <GsapReveal delayFrames={0} rise={20} style={{ alignItems: "flex-start" }}>
              <div style={{ ...labelStyle, position: "absolute", top: brand.composition.safe_area.top + 24, left: 80, right: 80 }}>
                {String(scene.label)}
              </div>
            </GsapReveal>
          ) : null}
        </AbsoluteFill>
      );
    }
    case "environment_scene": {
      const environment = (scene.environment ?? {}) as Record<string, unknown>;
      const environmentMotion =
        String(environment.motion ?? "static") === "static" && shotExecution.environmentAction !== "static"
          ? shotExecution.environmentAction
          : String(environment.motion ?? "static");
      return (
        <AbsoluteFill>
          <EnvironmentView
            kind={String(environment.kind ?? "abstract") as EnvironmentKind}
            motion={environmentMotion as EnvironmentMotion}
            intensity={typeof environment.intensity === "number" ? environment.intensity : 0.5}
            seed={`${scene.scene_id}-environment`}
          />
          {scene.label ? (
            <div
              style={{
                ...labelStyle,
                position: "absolute",
                bottom: brand.composition.safe_area.caption_band_bottom + 90,
                left: 80,
                right: 80,
              }}
            >
              {String(scene.label)}
            </div>
          ) : null}
        </AbsoluteFill>
      );
    }
    case "infographic":
      return (
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", padding: 80 }}>
          <div style={{ width: "100%" }}>
            {scene.headline ? <div style={titleStyle}>{String(scene.headline)}</div> : null}
            <div style={{ display: "flex", flexDirection: "column", gap: 30 }}>
              {(scene.metrics as Record<string, unknown>[]).map((metric, index) =>
                (scene.metrics as Record<string, unknown>[]).length > 2 ? (
                  <div key={index} style={{ display: "flex", gap: 30 }}>
                    <MetricCard
                      label={String(metric.label)}
                      value={String(metric.value)}
                      detail={metric.detail as string | null}
                      index={index}
                    />
                  </div>
                ) : (
                  <div key={index} style={{ display: "flex", gap: 30 }}>
                    <MetricCard
                      label={String(metric.label)}
                      value={String(metric.value)}
                      detail={metric.detail as string | null}
                      index={index}
                    />
                  </div>
                ),
              )}
            </div>
          </div>
        </AbsoluteFill>
      );
    default:
      return (
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
          <div style={titleStyle}>Unsupported scene family</div>
        </AbsoluteFill>
      );
  }
}

export const FamilyScene: React.FC<FamilySceneProps> = ({ scene }) => {
  ensureBrandFonts();
  const frame = useCurrentFrame();
  const { durationInFrames, fps } = useVideoConfig();
  const progress = frame / Math.max(1, durationInFrames);
  const shotExecution = resolveShotExecution(
    scene.shot as ShotPlan | undefined,
    String(scene.scene_id),
  );
  const contentFilter = colorTreatmentFilter(shotExecution.colorTreatment);
  const content = (
    <FadeThrough>
      <AbsoluteFill style={{ background: color("background_base") }}>
        <CameraMove seed={scene.scene_id}>
          <AtmosphericBackground seed={scene.scene_id} />
          <DepthBackdrop seed={`${scene.scene_id}-depth`} />
          <BackgroundActionLayer
            action={shotExecution.backgroundAction}
            seed={`${scene.scene_id}-bgaction`}
          />
        </CameraMove>
        <SafeAreaFrame>
          <DirectedCamera
            movement={shotExecution.cameraMovement}
            seed={`${scene.scene_id}-camera`}
          >
            <AbsoluteFill style={{ filter: contentFilter === "none" ? undefined : contentFilter }}>
              <AbsoluteFill style={{ transform: framingTransform(shotExecution.shotType) }}>
                <FamilyBody scene={scene} shotExecution={shotExecution} />
              </AbsoluteFill>
            </AbsoluteFill>
          </DirectedCamera>
        </SafeAreaFrame>
        <LightingOverlay direction={shotExecution.lightingDirection} />
        <BrandMark />
        <SceneProgress progress={progress} />
      </AbsoluteFill>
    </FadeThrough>
  );
  return (
    <SceneTransition kind={scene.transition_in as TransitionName} direction="in">
      <SceneTransition kind={scene.transition_out as TransitionName} direction="out">
        {content}
      </SceneTransition>
    </SceneTransition>
  );
};
