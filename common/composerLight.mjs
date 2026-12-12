import { toneAgainst } from "./markTone.mjs";
import { liftOf } from "./lift.mjs";
import { motionTokens, palettes } from "./tokens.mjs";

// desktop reads these loop times from --dur-loop in tokens.css; a test keeps the two equal
export const EDGE_FLOOR = 3;

export const COMPOSER_LIGHT = Object.freeze({
  width: 1.5,
  arc: 0.22,
  track: 0.36,
  lapMs: 1400,
  breatheMs: 1400,
  low: motionTokens.pulseLow,
  enterMs: motionTokens.enter,
  exitMs: motionTokens.exit,
  wash: 0.16,
});

export function composerLightMode({ markState = null, listening = false, disabled = false } = {}) {
  if (disabled) return null;
  if (markState === "needs") return { kind: "steady", warm: true };
  if (listening) return { kind: "breathe", warm: false };
  if (markState === "working") return { kind: "travel", warm: false };
  return null;
}

export function composerLightTones(accent, theme, warm = false) {
  const p = palettes[theme];
  if (warm) return { core: theme === "light" ? p.warningText : p.warning, wash: p.warning };
  if (!/^#[0-9a-f]{6}$/i.test(accent ?? "")) return { core: p.ink2, wash: p.ink3 };
  const lift = liftOf(accent);
  return theme === "light" ? { core: toneAgainst(accent, p.fill, EDGE_FLOOR), wash: lift } : { core: lift, wash: accent };
}

export function composerLightVars(accent, warm = false) {
  const light = composerLightTones(accent, "light", warm);
  const dark = composerLightTones(accent, "dark", warm);
  return { "--light-core-light": light.core, "--light-wash-light": light.wash, "--light-core-dark": dark.core, "--light-wash-dark": dark.wash };
}
