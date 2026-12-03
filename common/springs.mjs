import { motionTokens } from './tokens.mjs';

const SETTLE_EPS = 0.004;
const STEP = 0.001;

export function springAt(t, dampingRatio, response) {
  const w = (2 * Math.PI) / response;
  if (dampingRatio >= 1) return 1 - Math.exp(-w * t) * (1 + w * t);
  const wd = w * Math.sqrt(1 - dampingRatio * dampingRatio);
  return 1 - Math.exp(-dampingRatio * w * t) * (Math.cos(wd * t) + ((dampingRatio * w) / wd) * Math.sin(wd * t));
}

function settleSeconds(dampingRatio, response) {
  let last = 0;
  for (let i = 0; i * STEP < 3; i += 1) {
    const t = i * STEP;
    if (Math.abs(1 - springAt(t, dampingRatio, response)) > SETTLE_EPS) last = t;
  }
  return last + STEP;
}

export const SPRING_MS = Object.fromEntries(
  Object.entries(motionTokens.springs).map(([name, { dampingRatio, response }]) => [name, Math.round(settleSeconds(dampingRatio, response) * 1000)]),
);

export function springLinear(name, samples = 24) {
  const { dampingRatio, response } = motionTokens.springs[name];
  const d = settleSeconds(dampingRatio, response);
  const points = Array.from({ length: samples + 1 }, (_, i) => (i === 0 ? 0 : i === samples ? 1 : springAt((d * i) / samples, dampingRatio, response)));
  return `linear(${points.map((v) => String(Number(v.toFixed(3)))).join(', ')})`;
}

export function springConfig(name) {
  const { dampingRatio, response } = motionTokens.springs[name];
  const w = (2 * Math.PI) / response;
  return { stiffness: w * w, damping: 2 * dampingRatio * w, mass: 1 };
}

export function springEnergyAtSettle(name) {
  const { dampingRatio, response } = motionTokens.springs[name];
  const k = ((2 * Math.PI) / response) ** 2;
  const t = SPRING_MS[name] / 1000;
  const h = 1e-6;
  const rest = (tt) => 1 - springAt(tt, dampingRatio, response);
  const x = rest(t);
  const v = (rest(t + h) - rest(t - h)) / (2 * h);
  return (k * x * x + v * v) / k;
}
