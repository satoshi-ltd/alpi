import { EYE_SPLINE, MOTION_MIN, STILL } from "./agentMarks.mjs";

export const WAKE_MS = 480;
export const WAKE_FILL_MS = 120;
export const WAKE_INK_FROM = 0.85;
export const WAKE_STARTS = Object.freeze(["paused", "born"]);
export const WAKE_MIN_PX = MOTION_MIN;
export const WAKE_ASK_MS = 8000;
export const WAKE_SPLINE = EYE_SPLINE;

const [, , SLEEPY_GY, sleepy] = STILL.paused;
const at = (ms, gy, name, scale) => [ms / WAKE_MS, 0, gy, [name, scale, 0], [name, scale, 0]];

export const WAKE_KEYS = Object.freeze([
  at(0, SLEEPY_GY, sleepy[0], 1),
  at(WAKE_FILL_MS, SLEEPY_GY, sleepy[0], 1),
  at(200, 2, "blink", 1),
  at(280, 0, "rest", 1.1),
  at(400, 0, "rest", 1.1),
  [1, ...STILL.idle.slice(1)],
]);

export const wakeFill = (ms) => Math.max(0, Math.min(1, ms / WAKE_FILL_MS));
export const wakeRing = (ms, start) => (start === "paused" ? 1 - wakeFill(ms) : 0);
export const wakeEyesWhite = (ms) => Math.max(0, Math.min(1, (wakeFill(ms) - WAKE_INK_FROM) / (1 - WAKE_INK_FROM)));

export function canWake({ state, px, still = false, reduced = false, awake = true }) {
  return state === "idle" && px >= WAKE_MIN_PX && !still && !reduced && awake;
}

export function wakeStart({ before, state, born = false }) {
  if (before === "paused" && state === "idle") return "paused";
  return born ? "born" : null;
}
