import { describe, expect, it } from "vitest";
import { ACCENTS } from "../../../common/accents.mjs";
import { CLOSE_COLOUR, colourGap, lineUp, lookAlike } from "../../../common/lookAlike.mjs";

const hex = Object.fromEntries(ACCENTS);
const team = [
  { name: "default", is_default: true, shape: "twin", accent: "#111111" },
  { name: "doc", shape: "squircle", accent: hex.blue },
  { name: "zed", shape: "squircle", accent: hex.teal },
  { name: "me", shape: "heart", accent: hex.rose },
];

describe("lookAlike", () => {
  it("calls these accents close, in either theme, and no others", () => {
    const close = [];
    ACCENTS.forEach(([a, x], i) => ACCENTS.slice(i + 1).forEach(([b, y]) => { if (colourGap(x, y) < CLOSE_COLOUR) close.push(`${a}-${b}`); }));
    expect(close.sort()).toEqual(["amber-orange", "blue-sky", "green-lime", "sky-teal"]);
  });

  it("names the closest profile of the same shape and tells a repeat from a near one", () => {
    expect(lookAlike(team, "me", { shape: "squircle", accent: hex.sky })).toEqual({ name: "doc", same: false });
    expect(lookAlike(team, "me", { shape: "squircle", accent: hex.teal.toUpperCase() })).toEqual({ name: "zed", same: true });
  });

  it("ignores other shapes, far colours, the default profile and itself", () => {
    expect(lookAlike(team, "me", { shape: "bell", accent: hex.blue })).toBeNull();
    expect(lookAlike(team, "me", { shape: "squircle", accent: hex.rose })).toBeNull();
    expect(lookAlike(team, "me", { shape: "heart", accent: hex.rose })).toBeNull();
    expect(lookAlike([{ name: "default", shape: "round", accent: hex.amber }], "me", { shape: "round", accent: hex.amber })).toBeNull();
  });

  it("reads the retired grey as the sky it is drawn in", () => {
    expect(lookAlike(team, "me", { shape: "squircle", accent: "#7e8792" })).toEqual({ name: "doc", same: false });
  });

  it("survives a missing roster, a missing accent and a colour that is not a hex", () => {
    expect(lookAlike(undefined, "me", { shape: "round" })).toBeNull();
    expect(lookAlike([{ name: "old" }], "me", { shape: "round", accent: "var(--x)" })).toEqual({ name: "old", same: true });
  });
});

describe("lineUp", () => {
  it("puts the pick in its place and leaves the rest as they are", () => {
    const row = lineUp(team, "me", { shape: "bell", accent: hex.sky });
    expect(row.map((p) => p.name)).toEqual(["default", "doc", "zed", "me"]);
    expect(row[3]).toMatchObject({ shape: "bell", accent: hex.sky, mine: true });
    expect(row[1]).toBe(team[1]);
  });

  it("is absent without another profile to compare", () => {
    expect(lineUp([team[0], team[3]], "me", {})).toBeNull();
    expect(lineUp(undefined, "me", {})).toBeNull();
  });
});
