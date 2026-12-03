import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

import { motionTokens } from "../../../common/tokens.mjs";
import { SPRING_MS, springConfig, springLinear } from "../../../common/springs.mjs";
import { EXIT_FALLBACK_MS } from "../hooks/useExit.js";

const tokens = readFileSync(join(import.meta.dirname, "tokens.css"), "utf8");
const supports = tokens.match(/@supports \(animation-timing-function: linear\(0, 1\)\) \{([\s\S]*?)\n\}/)?.[1] ?? "";
const decl = (css, name) => css.match(new RegExp(`${name}:\\s*([^;]+);`))?.[1]?.trim();

describe("springs", () => {
  it("defines the three springs once in common tokens, exits shorter than entries", () => {
    expect(Object.keys(motionTokens.springs)).toEqual(["surface", "pop", "exit"]);
    expect(motionTokens.springs.surface.dampingRatio).toBe(1);
    expect(motionTokens.springs.exit.dampingRatio).toBe(1);
    expect(motionTokens.springs.pop.dampingRatio).toBeLessThan(1);
    expect(SPRING_MS.exit).toBeLessThan(SPRING_MS.surface);
  });

  it("samples the same springs into tokens.css behind @supports", () => {
    for (const name of ["surface", "pop", "exit"]) {
      expect(decl(supports, `--spring-${name}`), name).toBe(springLinear(name));
    }
    expect(decl(supports, "--dur-surface")).toBe(`${SPRING_MS.surface}ms`);
    expect(decl(supports, "--dur-pop")).toBe(`${SPRING_MS.pop}ms`);
    expect(decl(supports, "--dur-spring-exit")).toBe(`${SPRING_MS.exit}ms`);
  });

  it("falls back to the cubic curves where linear() is missing", () => {
    const root = tokens.slice(0, tokens.indexOf("@supports"));
    expect(decl(root, "--spring-surface")).toBe("var(--ease-enter)");
    expect(decl(root, "--spring-pop")).toBe("var(--ease-enter)");
    expect(decl(root, "--spring-exit")).toBe("var(--ease-exit)");
    expect(decl(root, "--dur-surface")).toBe("var(--dur-enter)");
    expect(decl(root, "--dur-spring-exit")).toBe("var(--dur-exit)");
  });

  it("only the critically damped springs settle without overshoot", () => {
    const peak = (name) => Math.max(...springLinear(name).slice(7, -1).split(", ").map(Number));
    expect(peak("surface")).toBeLessThanOrEqual(1);
    expect(peak("exit")).toBeLessThanOrEqual(1);
    expect(peak("pop")).toBeGreaterThan(1);
  });

  it("keeps a leaving surface mounted until its exit spring has settled", () => {
    expect(EXIT_FALLBACK_MS).toBeGreaterThanOrEqual(SPRING_MS.exit);
    for (const file of ["../primitives/Modal.jsx", "../primitives/Notification.jsx"]) {
      expect(readFileSync(join(import.meta.dirname, file), "utf8"), file).toMatch(/EXIT_FALLBACK_MS/);
    }
  });

  it("gives Reanimated the same spring as stiffness and damping at mass 1", () => {
    const { stiffness, damping, mass } = springConfig("surface");
    expect(mass).toBe(1);
    expect(Math.sqrt(stiffness)).toBeCloseTo((2 * Math.PI) / motionTokens.springs.surface.response, 6);
    expect(damping / (2 * Math.sqrt(stiffness))).toBeCloseTo(motionTokens.springs.surface.dampingRatio, 6);
  });
});

describe("organic, never jelly", () => {
  it("keeps the press a small sink, the tile settling without widening and the pop spring barely past its rest", async () => {
    const { motionTokens } = await import("../../../common/tokens.mjs");
    const { springAt } = await import("../../../common/springs.mjs");
    const { scale, squash } = motionTokens.press;
    expect(scale).toBeGreaterThanOrEqual(0.98);
    expect(squash.x).toBeLessThanOrEqual(1);
    expect(squash.x).toBeGreaterThanOrEqual(0.95);
    expect(squash.y).toBeGreaterThanOrEqual(0.95);
    for (const [name, { dampingRatio, response }] of Object.entries(motionTokens.springs)) {
      let peak = 0;
      for (let t = 0; t < 2; t += 0.001) peak = Math.max(peak, springAt(t, dampingRatio, response));
      expect(peak - 1, name).toBeLessThan(0.01);
    }
  });

  it("stretches a travelling selection by a few percent at most", () => {
    const glide = readFileSync(join(import.meta.dirname, "../primitives/GlideFill.module.css"), "utf8");
    const [, k] = glide.match(/scaleY\(([\d.]+)\)/);
    expect(Number(k)).toBeLessThanOrEqual(1.08);
  });
});
