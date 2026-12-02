import { describe, expect, it } from "vitest";
import { keepUnchanged } from "./stableList.js";

describe("keepUnchanged", () => {
  const a = { name: "a", model: "x", counts: { sessions: 1 } };
  const b = { name: "b", model: "y", counts: { sessions: 2 } };

  it("returns the very same list when a reload brought nothing new", () => {
    const prev = [a, b];
    expect(keepUnchanged(prev, [{ ...a, counts: { sessions: 1 } }, { ...b, counts: { sessions: 2 } }])).toBe(prev);
  });

  it("keeps the objects that did not change and takes the ones that did", () => {
    const changed = { ...b, counts: { sessions: 3 } };
    const out = keepUnchanged([a, b], [{ ...a }, changed]);
    expect(out[0]).toBe(a);
    expect(out[1]).toBe(changed);
  });

  it("follows the new order, additions and removals", () => {
    const c = { name: "c" };
    const out = keepUnchanged([a, b], [{ ...b }, c]);
    expect(out).toEqual([b, c]);
    expect(out[0]).toBe(b);
  });

  it("passes through a first load and a non-list", () => {
    const next = [a];
    expect(keepUnchanged([], next)).toBe(next);
    expect(keepUnchanged([a], null)).toBeNull();
  });
});
