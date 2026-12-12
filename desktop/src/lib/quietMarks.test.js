import { describe, expect, it } from "vitest";
import { QUIET, quietMark } from "../../../common/quietMarks.mjs";
import { TWIN_SHAPE } from "../../../common/shapes.mjs";

describe("quiet marks", () => {
  it("names the five quiet pages and the state each one wears", () => {
    expect(Object.fromEntries(Object.entries(QUIET).map(([kind, { state }]) => [kind, state]))).toEqual({
      activity: "idle", notifications: "done", schedule: "idle", unreachable: "offline", loadFailed: "failed",
    });
  });

  it("is Twin everywhere but the page that belongs to one profile", () => {
    expect(Object.entries(QUIET).filter(([, { own }]) => own).map(([kind]) => kind)).toEqual(["schedule"]);
    for (const kind of ["activity", "notifications", "unreachable", "loadFailed"]) {
      expect(quietMark(kind, { shape: "arch", accent: "#f05940" })).toEqual({ shape: TWIN_SHAPE, color: undefined, state: QUIET[kind].state });
    }
  });

  it("wears the profile's own mark on its schedule and falls back to Twin without one", () => {
    expect(quietMark("schedule", { shape: "arch", accent: "#f05940" })).toEqual({ shape: "arch", color: "#f05940", state: "idle" });
    expect(quietMark("schedule")).toEqual({ shape: TWIN_SHAPE, color: undefined, state: "idle" });
    expect(quietMark("schedule", { accent: "#f05940" }).shape).toBe(TWIN_SHAPE);
  });
});
