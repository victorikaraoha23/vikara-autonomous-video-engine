import type { ShotPlan } from "./shotPlan";

export type SubjectAction =
  | "idle"
  | "walking"
  | "running"
  | "hesitating"
  | "reaching"
  | "turning"
  | "pointing"
  | "presenting"
  | "thinking"
  | "celebrating";
export type EnvironmentAction = "static" | "receding" | "expanding" | "looping";
export type BackgroundAction = "none" | "drifting" | "pulsing" | "converging";

export const SUBJECT_ACTIONS: readonly SubjectAction[] = [
  "idle",
  "walking",
  "running",
  "hesitating",
  "reaching",
  "turning",
  "pointing",
  "presenting",
  "thinking",
  "celebrating",
];
export const ENVIRONMENT_ACTIONS: readonly EnvironmentAction[] = [
  "static",
  "receding",
  "expanding",
  "looping",
];
export const BACKGROUND_ACTIONS: readonly BackgroundAction[] = [
  "none",
  "drifting",
  "pulsing",
  "converging",
];

const SUBJECT_ACTION_KEYWORDS: Record<SubjectAction, readonly string[]> = {
  walking: [
    "walk", "walks", "walking", "cross", "crosses", "crossing", "step",
    "steps", "pace", "paces", "wander", "wanders", "wandering", "advance",
    "advances", "approach", "approaches", "moves through", "moving through",
    "move through", "traverses", "traverse", "enters", "enter", "follows",
    "follow",
  ],
  running: [
    "run", "runs", "running", "sprint", "sprints", "sprinting",
    "dash", "dashes", "dashing", "rush", "rushes", "rushing",
    "hurries", "hurry", "hurrying", "charges", "charge", "charging",
    "flees", "flee", "fleeing", "chases", "chase", "chasing",
  ],
  hesitating: [
    "hesitat", "hesitates", "hesitating", "pause", "pauses", "pausing",
    "waver", "wavers", "falter", "falters", "stalls", "stall", "stops",
    "stop", "freezes", "freeze", "holds back", "holding back", "reluctan",
    "stands still", "stands frozen", "frozen", "stuck", "paralyz", "paralys",
  ],
  pointing: [
    "point", "points", "pointing", "points at", "indicates", "indicate",
    "gestures at", "gesture at", "draws attention", "signals", "signal",
  ],
  presenting: [
    "present", "presents", "presenting", "showcase", "showcases",
    "showcasing", "introduces", "introduce", "introducing", "addresses",
    "address", "greets", "greet", "greeting", "welcomes", "welcome",
    "lays out", "lays it out",
  ],
  thinking: [
    "think", "thinks", "thinking", "ponder", "ponders", "pondering",
    "wonder", "wonders", "wondering", "consider", "considers",
    "considering", "muse", "muses", "musing", "daydream", "daydreams",
    "realiz", "realis", "has an idea", "gets an idea",
  ],
  celebrating: [
    "celebrat", "cheer", "cheers", "cheering", "cheered", "fist pump",
    "victor", "triumph", "hooray", "jumps for joy", "jumping for joy",
    "excited", "excitement", "throws arms up", "throws his arms up",
    "throws her arms up",
  ],
  reaching: [
    "reach", "reaches", "reaching", "touch", "touches", "touching", "grab",
    "grabs", "grasp", "grasps", "takes", "take", "picks up", "pick up",
    "extend", "extends", "holds", "holding", "lifts", "lift", "opens", "open",
  ],
  turning: [
    "turn", "turns", "turning", "look", "looks", "looking", "glance",
    "glances", "glancing", "face", "faces", "facing", "spin", "spins",
    "looks back", "turn away", "turns away", "look around", "looks around",
    "watches", "watching", "stares", "staring",
  ],
  idle: [
    "stand", "stands", "standing", "idle", "waits", "wait", "waiting",
    "remains", "remain", "sits", "sitting", "rests", "resting", "still",
    "centered", "centred",
  ],
};

const ENVIRONMENT_ACTION_KEYWORDS: Record<EnvironmentAction, readonly string[]> = {
  receding: [
    "reced", "retreat", "retreats", "pull away", "pulls away", "pulling away",
    "moves away", "move away", "moves past", "shrinks", "shrink", "fade back",
    "fades back", "falls away", "falls behind", "scrolls past", "travels past",
  ],
  expanding: [
    "expand", "expands", "expanding", "grow", "grows", "growing", "multiply",
    "multiplies", "multiplying", "widen", "widens", "widening", "opens up",
    "opens outward", "spread", "spreads", "spreading", "swell", "swells",
    "inflates", "stretches",
  ],
  looping: [
    "loop", "loops", "looping", "repeat", "repeats", "repeating", "circle",
    "circles", "circling", "circular", "cycle", "cycles", "cycling",
    "returns", "return", "spirals", "spiral", "revolve", "revolves",
    "spins around", "wraps around", "endless",
  ],
  static: [
    "static", "still", "fixed", "motionless", "frozen", "unchanging",
    "holds still", "remains", "steadily", "steady",
  ],
};

const BACKGROUND_ACTION_KEYWORDS: Record<BackgroundAction, readonly string[]> = {
  drifting: [
    "drift", "drifts", "drifting", "float", "floats", "floating", "particle",
    "particles", "dust", "motes", "wanders", "wandering", "circulate",
    "circulating", "suspended",
  ],
  pulsing: [
    "pulse", "pulses", "pulsing", "throb", "throbs", "throbbing", "breath",
    "breathes", "breathing", "flicker", "flickers", "flickering", "beat",
    "beats", "beating", "heartbeat", "rhythm", "rhythmic", "undulate",
  ],
  converging: [
    "converge", "converges", "converging", "gather", "gathers", "gathering",
    "focus", "focuses", "focusing", "close in", "closes in", "closing in",
    "narrow", "narrows", "narrowing", "funnel", "funnels", "funneling",
    "draws toward", "drawn toward", "pulls toward", "pulling toward",
  ],
  none: [],
};

function tokenize(text: string): string[] {
  return text.toLowerCase().split(/[^a-z0-9']+/).filter(Boolean);
}

function matches(text: string, keywords: readonly string[]): boolean {
  const lowered = text.toLowerCase();
  for (const keyword of keywords) {
    if (keyword.includes(" ")) {
      if (lowered.includes(keyword)) return true;
    } else {
      for (const token of tokenize(lowered)) {
        if (keyword === token || (keyword.length >= 4 && token.startsWith(keyword))) {
          return true;
        }
      }
    }
  }
  return false;
}

function resolveAction<Action extends string>(
  text: string,
  keywords: Record<Action, readonly string[]>,
  order: readonly Action[],
  defaultAction: Action,
  fieldName: string,
  unsupported: string[],
): Action {
  if (!text || !text.trim()) return defaultAction;
  for (const action of order) {
    if (matches(text, keywords[action])) return action;
  }
  unsupported.push(
    `${fieldName} "${text.slice(0, 80)}" has no supported action mapping; ` +
      `supported actions: ${order.join(", ")}`,
  );
  return defaultAction;
}

export type ShotExecution = {
  shotType: string;
  cameraMovement: string;
  lightingDirection: string;
  colorTreatment: string;
  subjectAction: SubjectAction;
  environmentAction: EnvironmentAction;
  backgroundAction: BackgroundAction;
  unsupported: string[];
};

const warnedScenes = new Set<string>();

function surfaceUnsupported(sceneId: string, unsupported: string[]): void {
  if (unsupported.length === 0 || warnedScenes.has(sceneId)) return;
  warnedScenes.add(sceneId);
  console.warn(
    `[shotContract] ${sceneId}: unsupported shot requests (defaults used): ` +
      unsupported.join("; "),
  );
}

export function resolveShotExecution(
  shot: ShotPlan | undefined,
  sceneId: string = "scene",
): ShotExecution {
  const unsupported: string[] = [];
  if (!shot) {
    return {
      shotType: "medium",
      cameraMovement: "static",
      lightingDirection: "ambient",
      colorTreatment: "neutral",
      subjectAction: "idle",
      environmentAction: "static",
      backgroundAction: "none",
      unsupported,
    };
  }
  const subjectAction = resolveAction(
    shot.subject_action ?? "",
    SUBJECT_ACTION_KEYWORDS,
    SUBJECT_ACTIONS,
    "idle",
    "subject_action",
    unsupported,
  );
  const environmentAction = resolveAction(
    shot.environment_action ?? "",
    ENVIRONMENT_ACTION_KEYWORDS,
    ENVIRONMENT_ACTIONS,
    "static",
    "environment_action",
    unsupported,
  );
  const backgroundAction = resolveAction(
    shot.background_action ?? "",
    BACKGROUND_ACTION_KEYWORDS,
    BACKGROUND_ACTIONS,
    "none",
    "background_action",
    unsupported,
  );
  surfaceUnsupported(sceneId, unsupported);
  return {
    shotType: shot.shot_type ?? "medium",
    cameraMovement: shot.camera_movement ?? "static",
    lightingDirection: shot.lighting_direction ?? "ambient",
    colorTreatment: shot.color_treatment ?? "neutral",
    subjectAction,
    environmentAction,
    backgroundAction,
    unsupported,
  };
}

const FRAMING_TRANSFORMS: Record<string, string> = {
  establishing: "scale(0.9)",
  wide: "scale(0.94)",
  medium: "none",
  close_up: "scale(1.18)",
  insert: "scale(1.3)",
  abstract: "none",
};

export function framingTransform(shotType: string): string {
  return FRAMING_TRANSFORMS[shotType] ?? "none";
}

const LIGHTING_OVERLAYS: Record<string, string> = {
  front:
    "radial-gradient(120% 90% at 50% 30%, rgba(255,255,255,0.05), transparent 60%)",
  side: "linear-gradient(100deg, rgba(255,255,255,0.07), transparent 55%)",
  back_light:
    "radial-gradient(90% 70% at 50% 8%, rgba(255,214,150,0.10), transparent 55%)",
  top: "linear-gradient(180deg, rgba(255,255,255,0.08), transparent 40%)",
  under:
    "linear-gradient(0deg, rgba(255,255,255,0.07), transparent 38%)",
  ambient: "none",
};

export function lightingOverlay(lightingDirection: string): string {
  return LIGHTING_OVERLAYS[lightingDirection] ?? LIGHTING_OVERLAYS.ambient;
}

const COLOR_TREATMENT_FILTERS: Record<string, string> = {
  neutral: "none",
  warm_accent: "saturate(1.12) hue-rotate(-8deg)",
  cold_accent: "saturate(1.05) hue-rotate(12deg) brightness(0.97)",
  high_contrast: "contrast(1.18) saturate(1.08)",
  muted: "saturate(0.72) brightness(0.94)",
  signature_accent: "saturate(1.2) contrast(1.06)",
};

export function colorTreatmentFilter(colorTreatment: string): string {
  return COLOR_TREATMENT_FILTERS[colorTreatment] ?? "none";
}
