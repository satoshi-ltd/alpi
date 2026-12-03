import { BRAND_INK } from "../../../common/shapes.mjs";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

import { ACCENTS, ACCENT_HEXES } from "../../../common/accents.mjs";
import {
  typography,
  alpha,
  fontStacks,
  spaceScale,
  spaceMicro,
  fontSizes,
  glyphSize,
  glyphSizeMd,
  lineHeights,
  palettes,
  radii,
  veils,
} from "../../../common/tokens.mjs";

const CSS = readFileSync(join(import.meta.dirname, "tokens.css"), "utf8");

function blockBody(selector) {
  const head = selector.exec(CSS);
  if (!head) return "";
  const open = CSS.indexOf("{", head.index);
  let depth = 0;
  for (let i = open; i < CSS.length; i += 1) {
    if (CSS[i] === "{") depth += 1;
    else if (CSS[i] === "}") {
      depth -= 1;
      if (depth === 0) return CSS.slice(open + 1, i);
    }
  }
  return "";
}

const ROOT = blockBody(/^:root\s*\{/m);
const DARK_MEDIA = blockBody(/:root:not\(\[data-mode="light"\]\)\s*\{/);
const DARK_TOGGLE = blockBody(/^\[data-mode="dark"\]\s*\{/m);

function numberVars(body) {
  const out = {};
  for (const m of body.matchAll(/--([a-z0-9-]+):\s*(-?[0-9.]+)(px)?;/g)) out[m[1]] = Number(m[2]);
  return out;
}

const IS_COLOR = /^(#[0-9a-f]{3,8}|rgba?\([^)]*\))$/i;

const tokenKey = (cssName) =>
  cssName.replace(/^c-/, "").replace(/-([a-z0-9])/g, (_, c) => c.toUpperCase());

function colorVars(body) {
  const out = {};
  for (const m of body.matchAll(/--([a-z0-9-]+):\s*([^;]+);/g)) {
    const value = m[2].trim();
    if (IS_COLOR.test(value)) out[tokenKey(m[1])] = value;
  }
  return out;
}

function normalizeColor(raw) {
  const value = raw.trim().toLowerCase().replace(/\s+/g, "");
  const fn = value.match(/^rgba?\(([^)]*)\)$/);
  if (!fn) return value;
  return `rgba(${fn[1].split(",").map((n) => String(Number(n))).join(",")})`;
}

const withoutVeil = ({ veil, floatTint, ...rest }) => rest;
const cssPalettes = () => {
  const light = withoutVeil(colorVars(ROOT));
  return { light, dark: { ...light, ...withoutVeil(colorVars(DARK_TOGGLE)) } };
};

function expectedNumbers() {
  const out = {};
  for (const name of ["xs", "sm", "md", "lg", "xl", "xxl", "display"]) out[`text-${{ xs: "meta", sm: "small", md: "ui", lg: "read", xl: "title", xxl: "detail", display: "display" }[name]}`] = fontSizes[name];
  for (const [name, value] of Object.entries(lineHeights)) out[`lh-${name}`] = value;
  for (const [name, value] of Object.entries(spaceScale)) out[`sp-${name}`] = value;
  for (const [name, value] of Object.entries(spaceMicro)) out[`space-${name}`] = value;
  for (const [name, value] of Object.entries(radii)) out[`r-${name}`] = value;
  for (const [name, value] of Object.entries(alpha)) out[`alpha-${name}`] = value;
  out["glyph-size"] = glyphSize;
  out["glyph-size-md"] = glyphSizeMd;
  return out;
}

describe("tokens.css against the shared token module", () => {
  it("parses the stylesheet at all, so a silent parse failure cannot fake a pass", () => {
    expect(ROOT.length).toBeGreaterThan(1000);
    expect(Object.keys(numberVars(ROOT)).length).toBeGreaterThanOrEqual(40);
    expect(Object.keys(expectedNumbers()).length).toBeGreaterThanOrEqual(30);
  });

  it("declares no spacing step beyond the scale and the micro nudges", () => {
    expect(CSS).not.toMatch(/--space-\d/);
  });

  it("declares the shared font stacks verbatim, since CSS cannot import them", () => {
    for (const role of ["sans", "mono"]) {
      const m = new RegExp(`--font-${role}:\\s*([^;]+);`).exec(CSS);
      expect(m, `--font-${role} is not declared`).not.toBeNull();
      expect(m[1].trim()).toBe(fontStacks[role]);
    }
  });

  it("declares every shared numeric token with the shared value", () => {
    const declared = numberVars(ROOT);
    const missing = [];
    const mismatched = [];
    for (const [name, value] of Object.entries(expectedNumbers())) {
      if (declared[name] === undefined) missing.push(`--${name}`);
      else if (declared[name] !== value) mismatched.push(`--${name}: css ${declared[name]} vs shared ${value}`);
    }
    expect(missing).toEqual([]);
    expect(mismatched).toEqual([]);
  });

  it("reads both palettes at all, so a silent parse failure cannot fake a pass", () => {
    const { light, dark } = cssPalettes();
    expect(Object.keys(light).length).toBeGreaterThanOrEqual(17);
    expect(Object.keys(colorVars(DARK_TOGGLE)).length).toBeGreaterThanOrEqual(13);
    for (const probe of ["bg", "bgInput", "ink", "line", "accent", "success"]) {
      expect(light[probe], probe).toMatch(/^(#|rgba)/);
      expect(dark[probe], probe).toMatch(/^(#|rgba)/);
    }
    expect(dark.bg).not.toBe(light.bg);
  });

  it("takes the dark values from a block both desktop dark selectors agree on", () => {
    const media = colorVars(DARK_MEDIA);
    expect(Object.keys(media).length).toBeGreaterThanOrEqual(13);
    expect(media).toEqual(colorVars(DARK_TOGGLE));
  });

  it.each(["light", "dark"])("declares exactly the shared palette in %s", (mode) => {
    const css = cssPalettes()[mode];
    expect(Object.keys(css).sort()).toEqual(Object.keys(palettes[mode]).sort());
    const mismatched = [];
    for (const [key, value] of Object.entries(palettes[mode])) {
      if (normalizeColor(css[key]) !== normalizeColor(value)) {
        mismatched.push(`${key}: css ${normalizeColor(css[key])} vs shared ${normalizeColor(value)}`);
      }
    }
    expect(mismatched).toEqual([]);
  });
});

describe("float shadow parts", () => {
  const decl = (body, name) => body.match(new RegExp(`--${name}:\\s*([^;]+);`))?.[1]?.trim();
  const layers = (value) => value.split(/,(?![^(]*\))/).map((l) => l.trim().replace(/\s+/g, " ")).sort();
  it.each([["light", ROOT], ["dark media", DARK_MEDIA], ["dark toggle", DARK_TOGGLE]])("rebuild the float shadow exactly at rest in %s", (_, body) => {
    const composed = `${decl(body, "float-edge")}, 0 ${decl(body, "float-y")} ${decl(body, "float-blur")} ${decl(body, "float-tint")}`;
    expect(layers(composed)).toEqual(layers(decl(body, "shadow-float")));
  });

  it.each([["dark media", DARK_MEDIA], ["dark toggle", DARK_TOGGLE]])("keep the dark 1 px edge above the drop shadow in %s, in the token's own order", (_, body) => {
    const ordered = (value) => value.split(/,(?![^(]*\))/).map((l) => l.trim().replace(/\s+/g, " "));
    const composed = `${decl(body, "float-edge")}, 0 ${decl(body, "float-y")} ${decl(body, "float-blur")} ${decl(body, "float-tint")}`;
    expect(ordered(composed)).toEqual(ordered(decl(body, "shadow-float")));
  });
});

describe("veil", () => {
  it("dims under a dialog with the shared veil of each mode", () => {
    expect(normalizeColor(colorVars(ROOT).veil)).toBe(normalizeColor(veils.light));
    expect(normalizeColor(colorVars(DARK_TOGGLE).veil)).toBe(normalizeColor(veils.dark));
    expect(normalizeColor(colorVars(DARK_MEDIA).veil)).toBe(normalizeColor(veils.dark));
  });
});

describe("accent palette", () => {
  it("offers twelve distinct six-digit hexes", () => {
    expect(ACCENT_HEXES).toHaveLength(12);
    expect(new Set(ACCENT_HEXES).size).toBe(12);
    for (const hex of ACCENT_HEXES) expect(hex).toMatch(/^#[0-9a-f]{6}$/);
  });

  it("names every swatch once, so the picker can label what it renders", () => {
    const names = ACCENTS.map(([name]) => name);
    expect(new Set(names).size).toBe(names.length);
    for (const name of names) expect(name).toMatch(/^[a-z]+$/);
  });

  it("keeps --accent tied to the brand ink of each theme", () => {
    for (const body of [DARK_MEDIA, DARK_TOGGLE]) {
      expect(normalizeColor(colorVars(body).accent)).toBe(BRAND_INK.dark);
    }
    expect(normalizeColor(colorVars(ROOT).accent)).toBe(BRAND_INK.light);
  });

  it("darkens the light-mode accent rather than letting the two drift apart", () => {
    const luma = (hex) => {
      const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
        .map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    const light = normalizeColor(colorVars(ROOT).accent);
    const dark = normalizeColor(colorVars(DARK_TOGGLE).accent);
    expect(luma(light)).toBeLessThan(luma(dark));
    // Readable as a link/label on the light ground it sits on.
    expect((1.05) / (luma(light) + 0.05)).toBeGreaterThan(4.5);
  });
});


describe("semantic typography roles", () => {
  it("maps every role to the ladder rung nearest mobile's size and the same leading", () => {
    const rung = { xs: "meta", sm: "small", base: "ui", md: "ui", lg: "chat", xl: "title", xxl: "detail", display: "display" };
    for (const [role, value] of Object.entries(typography)) {
      const cssRole = role.replace(/[A-Z]/g, (letter) => `-${letter.toLowerCase()}`);
      expect(ROOT).toContain(`--text-${cssRole}-size: var(--text-${rung[value.size]});`);
      expect(ROOT).toContain(`--text-${cssRole}-leading: var(--lh-${value.leading});`);
    }
  });
});
