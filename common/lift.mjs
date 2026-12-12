import { ACCENTS, nearestAccent } from "./accents.mjs";
import { toOklab } from "./shapes.mjs";

export const LIFT_RULE = Object.freeze({ step: 0.1, cap: 0.86, chroma: 0.82 });

export const HUE_TURN = Object.freeze({
  amber: -16, orange: -16, vermilion: -20, rose: -14, magenta: -16, violet: -14,
  indigo: 14, blue: 16, sky: -14, teal: 12, green: 30, lime: 16,
});

const gamma = (v) => {
  const c = Math.max(0, Math.min(1, v));
  return c <= 0.0031308 ? 12.92 * c : 1.055 * c ** (1 / 2.4) - 0.055;
};

function rgbOf(L, C, h) {
  const a = C * Math.cos((h * Math.PI) / 180);
  const b = C * Math.sin((h * Math.PI) / 180);
  const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3;
  const m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3;
  const s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3;
  return [4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s, -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s];
}

function hexFromOklch(L, C, h) {
  let chroma = C;
  for (let i = 0; i < 60 && !rgbOf(L, chroma, h).every((v) => v >= -0.0005 && v <= 1.0005); i++) chroma *= 0.97;
  return "#" + rgbOf(L, chroma, h).map((v) => Math.round(gamma(v) * 255).toString(16).padStart(2, "0")).join("");
}

export function liftFrom(hex, turn = 0) {
  const [L, a, b] = toOklab(hex.toLowerCase());
  const h = (((Math.atan2(b, a) * 180) / Math.PI + 360) % 360 + turn + 360) % 360;
  return hexFromOklch(Math.min(LIFT_RULE.cap, L + LIFT_RULE.step), Math.hypot(a, b) * LIFT_RULE.chroma, h);
}

export const LIFTS = Object.freeze(Object.fromEntries(ACCENTS.map(([name, hex]) => [hex, liftFrom(hex, HUE_TURN[name])])));

export function liftOf(hex) {
  if (!/^#[0-9a-f]{6}$/i.test(hex ?? "")) return null;
  const key = hex.toLowerCase();
  if (LIFTS[key]) return LIFTS[key];
  const near = nearestAccent(key);
  return liftFrom(key, near ? HUE_TURN[near[0]] : 0);
}

export function oklabMix(from, to, amount) {
  const [L1, a1, b1] = toOklab(from.toLowerCase());
  const [L2, a2, b2] = toOklab(to.toLowerCase());
  const a = a1 + (a2 - a1) * amount;
  const b = b1 + (b2 - b1) * amount;
  return hexFromOklch(L1 + (L2 - L1) * amount, Math.hypot(a, b), (((Math.atan2(b, a) * 180) / Math.PI) + 360) % 360);
}

const srgbMix = (colour, amount, ground) => {
  const channels = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  const [c, g] = [channels(colour), channels(ground)];
  return "#" + c.map((v, i) => Math.round(v * amount + g[i] * (1 - amount)).toString(16).padStart(2, "0")).join("");
};

const TINT_GROUND = "#ffffff";
const tintAmounts = new Map();

export function liftTintAmount(amount) {
  if (tintAmounts.has(amount)) return tintAmounts.get(amount);
  const target = ACCENTS.map(([, hex]) => toOklab(srgbMix(hex, amount, TINT_GROUND))[0]);
  let best = [Infinity, amount];
  for (let k = 5; k < 90; k++) {
    const candidate = k / 100;
    const drift = ACCENTS.reduce((sum, [, hex], i) => sum + toOklab(oklabMix(TINT_GROUND, LIFTS[hex], candidate))[0] - target[i], 0) / ACCENTS.length;
    if (Math.abs(drift) < best[0]) best = [Math.abs(drift), candidate];
  }
  tintAmounts.set(amount, best[1]);
  return best[1];
}

export function liftTint(accent, ground, amount) {
  const lift = liftOf(accent);
  return lift && Number.isFinite(amount) && /^#[0-9a-f]{6}$/i.test(ground ?? "") ? oklabMix(ground, lift, liftTintAmount(amount)) : null;
}
