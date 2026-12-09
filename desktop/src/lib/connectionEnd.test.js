import { describe, expect, it } from "vitest";
import { connectionEnd, endAfterDays, endChoices, supportsConnectionEnd } from "../../../common/connectionEnd.mjs";

const noon = new Date(2026, 11, 9, 12, 0).getTime();

describe("connection end", () => {
  it("offers never and the four presets, each with the date it lands on", () => {
    expect(endChoices(noon).map((c) => [c.label, c.detail])).toEqual([
      ["Never", "until you disable or delete it"],
      ["In 1 day", "10 Dec"],
      ["In 7 days", "16 Dec"],
      ["In 30 days", "8 Jan"],
      ["In 90 days", "9 Mar"],
    ]);
    expect(endChoices(noon)[0].expiresAt).toBeNull();
  });

  it("ends at the close of the local day", () => {
    const end = new Date(endAfterDays(7, noon) * 1000);
    expect([end.getFullYear(), end.getMonth(), end.getDate(), end.getHours(), end.getMinutes()]).toEqual([2026, 11, 16, 23, 59]);
  });

  it("words the end the way the console does", () => {
    expect(connectionEnd(null, noon)).toBeNull();
    expect(connectionEnd(endAfterDays(7, noon), noon)).toMatchObject({ text: "ends in 7 days", tone: "quiet", ended: false });
    expect(connectionEnd(endAfterDays(1, noon), noon)).toMatchObject({ text: "ends tomorrow", tone: "warning" });
    expect(connectionEnd(endAfterDays(0, noon), noon)).toMatchObject({ text: "ends today", tone: "warning" });
    expect(connectionEnd(Math.floor(noon / 1000) - 60, noon)).toMatchObject({ text: "ended 9 Dec", tone: "ended", ended: true });
    expect(connectionEnd(endAfterDays(3, noon), noon, true)).toMatchObject({ tone: "ended", ended: true });
  });

  it("is offered only by a daemon whose rows carry the key", () => {
    expect(supportsConnectionEnd([{ id: "host" }, { id: "a", status: "active" }])).toBe(false);
    expect(supportsConnectionEnd([{ id: "host", expires_at: null }])).toBe(true);
    expect(supportsConnectionEnd(null)).toBe(false);
  });
});
