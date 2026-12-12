import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

import { ACCENTS } from "../../../common/accents.mjs";
import { COMPOSER_LIGHT, composerLightMode, composerLightTones, composerLightVars } from "../../../common/composerLight.mjs";
import { HUE_TURN, LIFTS, LIFT_RULE, liftFrom, liftOf } from "../../../common/lift.mjs";
import { markTone } from "../../../common/markTone.mjs";
import { contrastRatio } from "../../../common/name.mjs";
import { toOklab } from "../../../common/shapes.mjs";
import { motionTokens, palettes } from "../../../common/tokens.mjs";

const LIFT = {
  amber: "#fec48f", orange: "#feb298", vermilion: "#fd8899", rose: "#fd9ac3", magenta: "#e780d5", violet: "#a08af7",
  indigo: "#9c8eef", blue: "#88b1fa", sky: "#72e5f6", teal: "#72cedc", green: "#41e0cd", lime: "#9de890",
};

const hueOf = (hex) => {
  const [, a, b] = toOklab(hex);
  return ((Math.atan2(b, a) * 180) / Math.PI + 360) % 360;
};
const lightnessOf = (hex) => toOklab(hex)[0];
const hueGap = (x, y) => Math.abs(((hueOf(x) - hueOf(y) + 540) % 360) - 180);

describe("lift", () => {
  it.each(ACCENTS)("pins the lift of %s and keeps it lighter, turned as stated and inside sRGB", (name, accent) => {
    const lift = LIFTS[accent];
    expect(lift).toBe(LIFT[name]);
    expect(lift).toMatch(/^#[0-9a-f]{6}$/);
    const rise = lightnessOf(lift) - lightnessOf(accent);
    expect(rise).toBeGreaterThan(0);
    expect(lightnessOf(lift)).toBeLessThanOrEqual(LIFT_RULE.cap + 0.005);
    expect(rise).toBeLessThanOrEqual(LIFT_RULE.step + 0.005);
    expect(Math.abs(hueGap(lift, accent) - Math.abs(HUE_TURN[name]))).toBeLessThan(1);
  });

  it("keeps a lift at least 60 % as chromatic as its accent", () => {
    for (const [, accent] of ACCENTS) {
      const [, a1, b1] = toOklab(accent);
      const [, a2, b2] = toOklab(LIFTS[accent]);
      expect(Math.hypot(a2, b2) / Math.hypot(a1, b1)).toBeGreaterThanOrEqual(0.6);
    }
  });

  it("derives a lift for an accent off the palette with the turn of its nearest accent, and for nothing else", () => {
    expect(liftOf("#3899E2")).toBe(LIFT.blue);
    const custom = "#3a96dd";
    expect(liftOf(custom)).toBe(liftFrom(custom, HUE_TURN.blue));
    for (const value of [undefined, null, "", "#abc", "blue"]) expect(liftOf(value)).toBeNull();
  });
});

describe("composer light mode", () => {
  it("lights a running turn, dictation and a waiting question, in that profile's colours", () => {
    expect(composerLightMode({ markState: "working" })).toEqual({ kind: "travel", warm: false });
    expect(composerLightMode({ markState: "idle", listening: true })).toEqual({ kind: "breathe", warm: false });
    expect(composerLightMode({ markState: "needs" })).toEqual({ kind: "steady", warm: true });
  });

  it("puts a waiting question before dictation and dictation before a running turn", () => {
    expect(composerLightMode({ markState: "needs", listening: true })).toEqual({ kind: "steady", warm: true });
    expect(composerLightMode({ markState: "working", listening: true })).toEqual({ kind: "breathe", warm: false });
  });

  it.each(["idle", "done", "failed", "paused", "offline", null, undefined])("draws nothing for %s", (markState) => {
    expect(composerLightMode({ markState })).toBeNull();
  });

  it("draws nothing for a disabled composer whatever the state", () => {
    expect(composerLightMode({ markState: "working", listening: true, disabled: true })).toBeNull();
    expect(composerLightMode({ markState: "needs", disabled: true })).toBeNull();
  });

  it("takes its timings from the motion tokens, and its loop from the desktop loop token", () => {
    const tokens = readFileSync(join(import.meta.dirname, "..", "styles", "tokens.css"), "utf8");
    expect(COMPOSER_LIGHT.low).toBe(motionTokens.pulseLow);
    expect(COMPOSER_LIGHT.enterMs).toBe(motionTokens.enter);
    expect(COMPOSER_LIGHT.exitMs).toBe(motionTokens.exit);
    expect(Number(tokens.match(/--dur-loop:\s*([0-9.]+)s;/)[1]) * 1000).toBe(COMPOSER_LIGHT.lapMs);
    expect(COMPOSER_LIGHT.breatheMs).toBe(COMPOSER_LIGHT.lapMs);
    expect(Number(tokens.match(/--pulse-low:\s*([0-9.]+);/)[1])).toBe(COMPOSER_LIGHT.low);
  });
});

describe("composer light tones", () => {
  it.each(ACCENTS)("holds 3:1 for %s against the pane and against the pill's own fill, in both themes", (_, accent) => {
    for (const theme of ["light", "dark"]) {
      const { core } = composerLightTones(accent, theme);
      expect(contrastRatio(core, palettes[theme].bgPane)).toBeGreaterThanOrEqual(3);
      expect(contrastRatio(core, palettes[theme].fill)).toBeGreaterThanOrEqual(3);
    }
  });

  it("deepens the accent in light only as far as the fill needs, and never lightens it", () => {
    for (const [, accent] of ACCENTS) {
      const core = composerLightTones(accent, "light").core;
      expect(lightnessOf(core)).toBeLessThanOrEqual(lightnessOf(accent) + 0.001);
      expect(lightnessOf(core)).toBeGreaterThanOrEqual(lightnessOf(markTone(accent, "light")) - 0.06);
    }
  });

  it("uses the lift in dark and the deepened accent in light, with the other as the wash", () => {
    const blue = "#3899e2";
    expect(composerLightTones(blue, "dark")).toEqual({ core: LIFT.blue, wash: blue });
    expect(composerLightTones(blue, "light")).toEqual({ core: "#3590d4", wash: LIFT.blue });
    expect(composerLightTones("#f0b447", "light").core).toBe("#b5800c");
  });

  it("uses the warning orange, its text tone in light, and holds 3:1", () => {
    const light = composerLightTones("#3899e2", "light", true);
    const dark = composerLightTones("#3899e2", "dark", true);
    expect(light.core).toBe(palettes.light.warningText);
    expect(dark.core).toBe(palettes.dark.warning);
    expect(contrastRatio(light.core, palettes.light.fill)).toBeGreaterThanOrEqual(3);
    expect(contrastRatio(dark.core, palettes.dark.fill)).toBeGreaterThanOrEqual(3);
  });

  it("keeps the default profile neutral: no accent, so ink, never a colour", () => {
    for (const theme of ["light", "dark"]) {
      expect(composerLightTones(null, theme)).toEqual({ core: palettes[theme].ink2, wash: palettes[theme].ink3 });
      expect(contrastRatio(composerLightTones(null, theme).core, palettes[theme].fill)).toBeGreaterThanOrEqual(3);
    }
  });

  it("hands the clients one variable per theme", () => {
    expect(composerLightVars("#3899e2")).toEqual({ "--light-core-light": "#3590d4", "--light-wash-light": LIFT.blue, "--light-core-dark": LIFT.blue, "--light-wash-dark": "#3899e2" });
  });
});
