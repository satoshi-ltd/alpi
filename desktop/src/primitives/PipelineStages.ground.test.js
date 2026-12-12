import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

import { phaseGround, PHASE_GROUND, PHASE_RING } from "../../../common/pipelinePhases.mjs";

const css = readFileSync(join(import.meta.dirname, "PipelineStages.module.css"), "utf8");
const groundOf = (state) => css.match(new RegExp(`\\.chip\\[data-state="${state}"\\]\\s*\\{([^}]*)\\}`))?.[1] ?? "";
const kebab = (token) => token.replace(/[A-Z]/g, (m) => `-${m.toLowerCase()}`);

describe("the pipeline chip's ground", () => {
  it("tints only the blocked state, at the percentage common/ declares, and no longer paints a finished phase", () => {
    expect(Object.keys(PHASE_GROUND)).toEqual(["blocked"]);
    for (const [state, [token, alpha]] of Object.entries(PHASE_GROUND)) {
      expect(groundOf(state)).toContain(`color-mix(in srgb, var(--c-${token}) ${Math.round(alpha * 100)}%, transparent)`);
    }
    expect(groundOf("completed")).toBe("");
    expect(css).not.toContain("--c-success");
  });

  it("rings a blocked phase with the error ink common/ declares, and no other state", () => {
    const [token, width] = PHASE_RING.blocked;
    expect(groundOf("blocked")).toContain(`box-shadow: inset 0 0 0 ${width}px var(--c-${kebab(token)})`);
    for (const state of ["current", "pending", "skipped"]) expect(groundOf(state)).not.toContain("box-shadow");
  });

  it("leaves running on the neutral ground, so only the folding object says it works", () => {
    expect(PHASE_GROUND.current).toBeUndefined();
    expect(groundOf("current")).toContain("var(--selected)");
    expect(css).not.toMatch(/data-state="current"\]\s*\{[^}]*c-(success|warning|danger)/);
    expect(css).not.toContain("--c-warning");
  });

  it("makes a waiting phase quiet: no fill and the ink 3 text of a todo step", () => {
    expect(groundOf("pending")).toContain("background: transparent");
    expect(css).toMatch(/\.chip\[data-state="pending"\] \.slug\s*\{\s*color: var\(--ink-3\)/);
  });
});


describe("native phase grounds", () => {
  it("uses each theme's status palette with the specified opacity", () => {
    expect(phaseGround("blocked", { danger: "#c14545" })).toBe("rgba(193, 69, 69, 0.14)");
    expect(phaseGround("blocked", { danger: "#d4877c" })).toBe("rgba(212, 135, 124, 0.14)");
    expect(phaseGround("blocked", { danger: "#c00" })).toBe("rgba(204, 0, 0, 0.14)");
  });

  it("keeps nonterminal phases neutral and falls back for missing status colours", () => {
    for (const state of ["current", "pending", "skipped", "completed", "unknown"]) {
      expect(phaseGround(state, { success: "#3fb37a", danger: "#c14545" })).toBeNull();
    }
    expect(phaseGround("blocked", {})).toBeNull();
    expect(phaseGround("blocked", { danger: "invalid" })).toBeNull();
  });
});
