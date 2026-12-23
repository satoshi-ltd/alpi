import { LEGACY_ACCENTS } from "./accents.mjs";
import { markTone } from "./markTone.mjs";
import { isDefaultProfile } from "./rosterOrder.mjs";
import { FALLBACK_ACCENT, isHexColour, profileShape, shapeOf, toOklab } from "./shapes.mjs";

export const CLOSE_COLOUR = 8;
export const LINE_UP_LABEL = "With your other profiles";

const hexOf = (accent) => {
  const hex = isHexColour(accent) ? accent.toLowerCase() : FALLBACK_ACCENT;
  return LEGACY_ACCENTS[hex] ?? hex;
};

export function colourGap(first, second) {
  const [a, b] = [hexOf(first), hexOf(second)];
  return Math.min(...["light", "dark"].map((theme) => {
    const [x, y] = [toOklab(markTone(a, theme)), toOklab(markTone(b, theme))];
    return 100 * Math.hypot(x[0] - y[0], x[1] - y[1], x[2] - y[2]);
  }));
}

export function lineUp(profiles, name, look) {
  const list = Array.isArray(profiles) ? profiles : [];
  if (!list.some((p) => p.name !== name && !isDefaultProfile(p))) return null;
  return list.map((p) => (p.name === name ? { ...p, ...look, mine: true } : p));
}

export function lookAlike(profiles, name, look) {
  const shape = shapeOf(look?.shape);
  let best = null;
  for (const p of Array.isArray(profiles) ? profiles : []) {
    if (p.name === name || isDefaultProfile(p) || profileShape(p) !== shape) continue;
    const gap = colourGap(look?.accent, p.accent);
    if (gap < CLOSE_COLOUR && (!best || gap < best.gap)) best = { name: p.name, gap };
  }
  return best && { name: best.name, same: best.gap === 0 };
}

export const lineUpWords = (row, label) => `${LINE_UP_LABEL}: ${row.map((p) => (p.mine ? `${label(p.name)} (this one)` : label(p.name))).join(", ")}`;

export const alikeWords = ({ same }) => (same ? ["Same look as ", "."] : ["Easy to mix up with ", ": same shape, close colour."]);
