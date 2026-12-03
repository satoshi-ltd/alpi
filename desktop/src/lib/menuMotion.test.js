import { describe, expect, it } from "vitest";

import { menuMotion } from "./menuMotion.js";

describe("a menu's motion from its placement", () => {
  it("drifts out of its anchor and grows from the corner nearest it", () => {
    expect(menuMotion("down", "left")).toEqual({ "--menu-dy": "-4px", transformOrigin: "top left" });
    expect(menuMotion("down", "right")).toEqual({ "--menu-dy": "-4px", transformOrigin: "top right" });
    expect(menuMotion("up", "left")).toEqual({ "--menu-dy": "4px", transformOrigin: "bottom left" });
    expect(menuMotion("up", "right")).toEqual({ "--menu-dy": "4px", transformOrigin: "bottom right" });
  });
});
