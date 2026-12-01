import { describe, expect, it } from "vitest";
import { LEGACY_EFFORTS, effortLabel, effortLevels, effortOptions } from "../../../common/reasoningEfforts.mjs";

describe("reasoning efforts", () => {
  it("offers the levels the daemon lists, in its order", () => {
    expect(effortLevels({ reasoning_efforts: ["low", "medium", "high", "xhigh", "max"] })).toEqual(["low", "medium", "high", "xhigh", "max"]);
  });

  it("falls back to low, medium and high when a daemon lists nothing usable", () => {
    for (const detail of [undefined, {}, { reasoning_efforts: null }, { reasoning_efforts: [] }, { reasoning_efforts: [3, ""] }]) {
      expect(effortLevels(detail)).toEqual(LEGACY_EFFORTS);
    }
  });

  it("keeps an unknown future level by its own name and drops repeats", () => {
    expect(effortLevels({ reasoning_efforts: ["minimal", "low", "low"] })).toEqual(["minimal", "low"]);
    expect(effortOptions(["minimal"]).map((o) => [o.value, o.label, o.short])).toEqual([["", "Default", "Default"], ["minimal", "minimal", "minimal"]]);
  });

  it("names every level and gives a stored value its own label, never Default", () => {
    expect(effortOptions(["low", "medium", "high", "xhigh", "max"]).map((o) => o.label)).toEqual(["Default", "Low", "Medium", "High", "Extra high", "Max"]);
    expect(effortOptions(["xhigh"])[1].short).toBe("X-high");
    expect(effortOptions(["max"])[1].caption).toMatch(/slow and costly/);
    expect(effortLabel("max")).toBe("Max");
    expect(effortLabel("")).toBe("Default");
    expect(effortLabel(undefined)).toBe("Default");
  });
});
