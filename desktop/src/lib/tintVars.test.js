import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

import { ACCENTS } from "../../../common/accents.mjs";
import { mixHex } from "../../../common/color.mjs";
import { LIFTS, liftOf, liftTint, liftTintAmount, oklabMix } from "../../../common/lift.mjs";
import { accentTint } from "../../../common/tint.mjs";
import { palettes } from "../../../common/tokens.mjs";
import { toOklab } from "../../../common/shapes.mjs";
import { tintVars } from "./tintVars.js";

const TOKENS = readFileSync(join(import.meta.dirname, "..", "styles", "tokens.css"), "utf8");
const DRAWN = [0.1, 0.11, 0.14, 0.18, 0.24];
const GROUND = palettes.light.bgPane;
const chroma = (hex) => Math.hypot(toOklab(hex)[1], toOklab(hex)[2]);

function block(name) {
  const rule = { light: /:root \{[\s\S]*?\n\}/, dark: /@media \(prefers-color-scheme: dark\) \{\s*:root:not\(\[data-mode="light"\]\) \{[\s\S]*?\n  \}/, mode: /\[data-mode="dark"\] \{[\s\S]*?\n\}/ }[name];
  return TOKENS.match(rule)[0];
}
const varOf = (css, name) => css.match(new RegExp(`${name}:\\s*([^;]+);`))?.[1].trim();

describe("lift tints", () => {
  it("pins the lift amount that keeps the lightness of each mix the clients draw", () => {
    expect(Object.fromEntries(DRAWN.map((a) => [a, liftTintAmount(a)]))).toEqual({ 0.1: 0.15, 0.11: 0.17, 0.14: 0.22, 0.18: 0.28, 0.24: 0.37 });
  });

  it.each(DRAWN)("keeps the lightness of a %s mix within 0.02 on white, and carries more chroma", (amount) => {
    let drift = 0;
    let before = 0;
    let after = 0;
    for (const [, accent] of ACCENTS) {
      const old = mixHex(accent, amount, GROUND);
      const next = liftTint(accent, GROUND, amount);
      const rgbToHex = (rgb) => "#" + rgb.match(/\d+/g).map((v) => Number(v).toString(16).padStart(2, "0")).join("");
      drift += toOklab(next)[0] - toOklab(rgbToHex(old))[0];
      before += chroma(rgbToHex(old));
      after += chroma(next);
    }
    expect(Math.abs(drift / ACCENTS.length)).toBeLessThan(0.02);
    expect(after / before).toBeGreaterThan(1.07);
  });

  it("changes nothing in dark and nothing for a colour that has no lift", () => {
    for (const [, accent] of ACCENTS) expect(accentTint(accent, palettes.dark.bgPane, 0.11, "dark")).toBe(mixHex(accent, 0.11, palettes.dark.bgPane));
    expect(accentTint("var(--accent)", GROUND, 0.11, "light")).toBe(mixHex("var(--accent)", 0.11, GROUND));
    expect(accentTint("#3899e2", GROUND, 0.11, "light")).toBe(liftTint("#3899e2", GROUND, 0.11));
  });

  it("mixes in OKLab: the ends are the inputs and the midpoint keeps the hue between them", () => {
    expect(oklabMix("#ffffff", "#3899e2", 0)).toBe("#ffffff");
    expect(oklabMix("#ffffff", "#3899e2", 1)).toBe("#3899e2");
  });
});

describe("tokens.css tint recipe", () => {
  it("declares the light recipe from the lift amounts and the dark recipe as the original mixes", () => {
    const light = block("light");
    expect(varOf(light, "--lift-weight")).toBe("100%");
    expect(varOf(light, "--tint-space")).toBe("oklab");
    for (const [name, amount] of [["--t11", 0.11], ["--t14", 0.14], ["--t18", 0.18], ["--t24", 0.24]]) {
      expect(varOf(light, name)).toBe(`${Math.round(liftTintAmount(amount) * 100)}%`);
    }
    for (const css of [block("dark"), block("mode")]) {
      expect(varOf(css, "--lift-weight")).toBe("0%");
      expect(varOf(css, "--tint-space")).toBe("srgb");
      for (const [name, amount] of [["--t11", 11], ["--t14", 14], ["--t18", 18], ["--t24", 24]]) expect(varOf(css, name)).toBe(`${amount}%`);
    }
  });
});

describe("tintVars", () => {
  it("hands a palette accent and its lift", () => {
    expect(tintVars("#3899e2")).toEqual({ "--c": "#3899e2", "--c-lift": LIFTS["#3899e2"] });
    expect(tintVars("#3899e2", "--u-accent", "--u-lift")).toEqual({ "--u-accent": "#3899e2", "--u-lift": LIFTS["#3899e2"] });
  });

  it("gives an accent off the palette a lift of its own", () => {
    expect(tintVars("#3a96dd")["--c-lift"]).toBe(liftOf("#3a96dd"));
  });

  it("keeps a colour that is not a hex on today's mix, whatever the theme asks", () => {
    expect(tintVars("var(--accent)")).toEqual({ "--c": "var(--accent)", "--c-lift": "var(--accent)", "--lift-weight": "0%", "--tint-space": "srgb", "--t11": "11%", "--t14": "14%", "--t18": "18%", "--t24": "24%" });
  });
});
