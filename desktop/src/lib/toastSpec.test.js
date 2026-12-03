import { describe, expect, it } from "vitest";

import { UNDO_WINDOW_MS } from "../../../common/undoBatch.mjs";
import {
  TOAST,
  TOAST_MS,
  addToast,
  capPile,
  leadState,
  pileHeight,
  pileLayout,
  pileOrder,
  toastFailed,
  toastLabel,
  toastSpec,
} from "../../../common/toastSpec.mjs";

describe("one toast spec for both clients", () => {
  it("takes a plain string as a one-line info toast", () => {
    expect(toastSpec("Copied")).toMatchObject({ title: "Copied", hint: "", kind: "info", persistent: false, duration: TOAST_MS.line, subject: null });
  });

  it("lasts 2.8 s for one line, 4 s with a hint, 6 s with an action or for any error, and never shorter", () => {
    expect(toastSpec({ title: "Saved" }).duration).toBe(2800);
    expect(toastSpec({ title: "Reconnected", hint: "The running turn was recovered" }).duration).toBe(4000);
    expect(toastSpec({ title: "Deleted", action: "Undo", onAction: () => {} }).duration).toBe(6000);
    expect(toastSpec({ title: "Couldn’t save", kind: "danger" }).duration).toBe(6000);
    expect(toastSpec({ title: "Couldn’t save", kind: "danger", duration: 2000 }).duration).toBe(6000);
    expect(toastSpec({ title: "Running again", kind: "success", duration: 1000 }).duration).toBe(2800);
    expect(toastSpec({ title: "Installing", duration: 12000 }).duration).toBe(12000);
  });

  it("keeps an error with an action until dismissed, and nothing else unless asked", () => {
    expect(toastSpec({ title: "Couldn’t reach mirai", kind: "danger", action: "Retry", onAction: () => {} }).persistent).toBe(true);
    expect(toastSpec({ title: "Couldn’t reach mirai", kind: "danger" }).persistent).toBe(false);
    expect(toastSpec({ title: "Deleted", action: "Undo", onAction: () => {} }).persistent).toBe(false);
    expect(toastSpec({ title: "Pairing", persistent: true }).persistent).toBe(true);
  });

  it("drops an action that has nothing to run", () => {
    expect(toastSpec({ title: "Deleted", action: "Undo" })).toMatchObject({ action: "", onAction: null });
  });

  it("turns an error into a plain hint and never repeats the title", () => {
    expect(toastFailed("Couldn’t save settings", new Error("Error: The daemon took too long to answer."))).toMatchObject({ title: "Couldn’t save settings", kind: "danger" });
    expect(toastSpec(toastFailed("Couldn’t save settings", "Error: boom")).hint).not.toMatch(/^Error:/);
    expect(toastSpec(toastFailed("Couldn’t save", "")).hint).toBe("");
    expect(toastSpec({ title: "Copy failed", hint: "Copy failed", kind: "danger" }).hint).toBe("");
  });

  it("names the profile or workgroup a toast is about", () => {
    expect(toastSpec({ title: "doc paused", subject: "doc" }).subject).toEqual({ kind: "profile", name: "doc" });
    expect(toastSpec({ title: "alpha deleted", subject: { kind: "workgroup", name: "alpha", accent: "#f00", profile: "doc" } }).subject).toEqual({ kind: "workgroup", name: "alpha", shape: null, accent: "#f00", hub: "doc" });
  });

  it("leads with the subject's mark in done, failed or needs, else idle", () => {
    expect(leadState("success")).toBe("done");
    expect(leadState("danger")).toBe("failed");
    expect(leadState("warning")).toBe("needs");
    expect(leadState("info")).toBe("idle");
  });

  it("reads as the title, then the hint, to a screen reader", () => {
    expect(toastLabel({ title: "Reconnected", hint: "The running turn was recovered", count: 1 })).toBe("Reconnected. The running turn was recovered");
    expect(toastLabel({ title: "Copied", hint: "", count: 3 })).toBe("Copied ×3");
  });

  it("keeps the undo window as long as the action toast that offers it", () => {
    expect(UNDO_WINDOW_MS).toBe(TOAST_MS.action);
  });
});

describe("the pile", () => {
  const add = (items, input, seq, now = seq * 10_000) => addToast(items, toastSpec(input), { now, seq });

  it("counts a repeat within two seconds instead of stacking it, and stacks it after", () => {
    let r = add([], "Copied", 1, 0);
    r = add(r.items, "Copied", 2, 1500);
    expect(r.items).toHaveLength(1);
    expect(r.items[0]).toMatchObject({ count: 2, rev: 1 });
    expect(r.fresh).toBe(false);
    r = add(r.items, "Copied", 3, 4000);
    expect(r.items).toHaveLength(2);
  });

  it("announces a new toast and a pinned toast that changes its words, never a repeat", () => {
    let r = add([], "Copied", 1, 0);
    expect(r.announce).toBe(true);
    r = add(r.items, "Copied", 2, 500);
    expect(r.announce).toBe(false);
    r = add(r.items, { id: "undo", title: "Deleted 1 notification", action: "Undo", onAction: () => {} }, 3);
    expect(r.announce).toBe(true);
    r = add(r.items, { id: "undo", title: "Deleted 1 notification", action: "Undo", onAction: () => {} }, 4);
    expect(r.announce).toBe(false);
    r = add(r.items, { id: "undo", title: "Deleted 2 notifications", action: "Undo", onAction: () => {} }, 5);
    expect(r.announce).toBe(true);
  });

  it("updates an id-pinned toast in place", () => {
    let r = add([], { id: "undo", title: "Deleted 1 notification", action: "Undo", onAction: () => {} }, 1);
    r = add(r.items, { id: "undo", title: "Deleted 2 notifications", action: "Undo", onAction: () => {} }, 2);
    expect(r.items).toHaveLength(1);
    expect(r.items[0]).toMatchObject({ key: "undo", title: "Deleted 2 notifications", pinned: true, rev: 1 });
  });

  it("holds three, evicting the oldest transient toast first and never an id-pinned one", () => {
    let r = add([], { id: "undo", title: "Deleted", action: "Undo", onAction: () => {} }, 1);
    r = add(r.items, { title: "Couldn’t reach mirai", kind: "danger", action: "Retry", onAction: () => {} }, 2);
    r = add(r.items, "Copied", 3);
    r = add(r.items, "Saved", 4);
    expect(r.items.map((x) => x.title)).toEqual(["Deleted", "Couldn’t reach mirai", "Saved"]);
    expect(capPile(r.items)).toBe(r.items);
  });

  it("puts errors and persistent toasts in front, then the newest", () => {
    let r = add([], "Saved", 1);
    r = add(r.items, { title: "Couldn’t save", kind: "danger" }, 2);
    r = add(r.items, "Copied", 3);
    expect(pileOrder(r.items).map((x) => x.title)).toEqual(["Couldn’t save", "Copied", "Saved"]);
  });

  it("peeks two cards 10 px above the front, each 5 % narrower and cut to the front's height", () => {
    expect(pileLayout([48, 64, 48], false)).toEqual([
      { y: 0, scale: 1, clip: null },
      { y: -TOAST.peek, scale: 0.95, clip: 48 },
      { y: -2 * TOAST.peek, scale: 0.9, clip: 48 },
    ]);
    expect(pileHeight([48, 64, 48], false)).toBe(68);
  });

  it("fans out into a column of whole cards 8 px apart", () => {
    expect(pileLayout([48, 64, 48], true)).toEqual([
      { y: 0, scale: 1, clip: null },
      { y: -56, scale: 1, clip: null },
      { y: -128, scale: 1, clip: null },
    ]);
    expect(pileHeight([48, 64, 48], true)).toBe(176);
    expect(pileHeight([], true)).toBe(0);
  });
});
