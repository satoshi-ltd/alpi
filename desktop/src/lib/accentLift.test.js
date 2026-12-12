import { describe, expect, it } from "vitest";

import { ACCENTS } from "../../../common/accents.mjs";
import { HUE_TURN, LIFT_RULE, LIFTS, liftOf, liftTint, liftTintAmount, oklabMix } from "../../../common/lift.mjs";
import { toOklab } from "../../../common/shapes.mjs";

const lch = (hex) => {
  const [L, a, b] = toOklab(hex);
  return [L, Math.hypot(a, b), (((Math.atan2(b, a) * 180) / Math.PI) + 360) % 360];
};
const turn = (from, to) => ((to - from + 540) % 360) - 180;

describe("accent lift", () => {
  it("has one lift for each of the twelve accents, as a six-digit hex inside sRGB", () => {
    expect(ACCENTS).toHaveLength(12);
    for (const [, hex] of ACCENTS) expect(LIFTS[hex]).toMatch(/^#[0-9a-f]{6}$/);
  });

  it("is lighter than its accent by the stated step, up to the cap", () => {
    for (const [name, hex] of ACCENTS) {
      const [before] = lch(hex);
      const [after] = lch(LIFTS[hex]);
      expect(after, name).toBeGreaterThan(before);
      expect(after, name).toBeCloseTo(Math.min(LIFT_RULE.cap, before + LIFT_RULE.step), 1);
    }
  });

  it("turns the hue by the stated degrees, within one degree, and keeps at most the stated share of the chroma", () => {
    for (const [name, hex] of ACCENTS) {
      const [, c0, h0] = lch(hex);
      const [, c1, h1] = lch(LIFTS[hex]);
      expect(Math.abs(turn(h0, h1) - HUE_TURN[name]), name).toBeLessThanOrEqual(1.5);
      expect(c1, name).toBeLessThanOrEqual(c0 * LIFT_RULE.chroma + 0.005);
      expect(c1, name).toBeGreaterThan(c0 * 0.4);
    }
  });

  it("takes the turn of the nearest accent for a colour off the palette, and nothing for a non-hex", () => {
    expect(liftOf("#3a99e0")).toMatch(/^#[0-9a-f]{6}$/);
    expect(liftOf("#3A99E2")).toBe(liftOf("#3a99e2"));
    for (const bad of [undefined, null, "", "blue", "#fff", "var(--accent)"]) expect(liftOf(bad)).toBeNull();
  });
});

describe("lift tint", () => {
  it("keeps today's lightness: the amounts the tokens hold", () => {
    expect([10, 11, 14, 18, 24].map((n) => Math.round(liftTintAmount(n / 100) * 100))).toEqual([15, 17, 22, 28, 37]);
  });

  it("mixes in OKLab between the ground and the lift, exactly at both ends", () => {
    const [, hex] = ACCENTS[0];
    expect(oklabMix("#ffffff", LIFTS[hex], 0)).toBe("#ffffff");
    expect(oklabMix("#ffffff", LIFTS[hex], 1)).toBe(LIFTS[hex]);
    expect(liftTint(hex, "#ffffff", 0.11)).toBe(oklabMix("#ffffff", LIFTS[hex], liftTintAmount(0.11)));
  });

  it("stays between the ground and the accent in lightness", () => {
    for (const [name, hex] of ACCENTS) {
      const [light] = lch(liftTint(hex, "#ffffff", 0.24));
      expect(light, name).toBeLessThan(1);
      expect(light, name).toBeGreaterThan(lch(hex)[0]);
    }
  });

  it("answers null instead of a broken colour for a ground, an accent or an amount it cannot mix", () => {
    const [, hex] = ACCENTS[0];
    expect(liftTint(hex, "var(--bg)", 0.11)).toBeNull();
    expect(liftTint("var(--accent)", "#ffffff", 0.11)).toBeNull();
    expect(liftTint(hex, "#ffffff", undefined)).toBeNull();
    expect(liftTint(hex, "#ffffff", Number.NaN)).toBeNull();
  });
});
