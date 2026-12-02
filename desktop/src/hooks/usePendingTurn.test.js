import { describe, expect, it } from "vitest";
import { act, renderHook } from "@testing-library/react";
import { createTurnsStore } from "../lib/turnsStore.js";
import { useForegroundTurn, usePendingProfiles, usePendingTurn } from "./usePendingTurn.js";

const VIEW = { kind: "profile", profile: "doc", sessionId: "s1" };
const SCOPE = { view: VIEW, activeProfileName: "doc", activeConnectionId: "local" };
const TURN = { requestId: "r1", profile: "doc", connectionId: "local", sessionId: "s1", at: 1, assistantPreview: "" };

function counted(hook) {
  let renders = 0;
  const view = renderHook(() => {
    renders += 1;
    return hook();
  });
  return { view, renders: () => renders };
}

function stream(store, deltas) {
  for (let i = 0; i < deltas; i += 1) {
    act(() => store.set((prev) => ({ ...prev, r1: { ...prev.r1, assistantPreview: `${prev.r1.assistantPreview}x` } })));
  }
}

describe("pending turn selectors", () => {
  it("keeps the app's view of the foreground turn still while its text streams", () => {
    const store = createTurnsStore();
    store.set({ r1: TURN });
    const { view, renders } = counted(() => useForegroundTurn(store, SCOPE));
    const before = renders();
    const first = view.result.current;
    stream(store, 20);
    expect(renders()).toBe(before);
    expect(view.result.current).toBe(first);
    expect(first).toMatchObject({ requestId: "r1", sessionId: "s1", profile: "doc", ended: false });
  });

  it("moves the app's view when the turn ends, fails or disappears", () => {
    const store = createTurnsStore();
    store.set({ r1: TURN });
    const { view } = counted(() => useForegroundTurn(store, SCOPE));
    act(() => store.set((prev) => ({ ...prev, r1: { ...prev.r1, ended: true } })));
    expect(view.result.current.ended).toBe(true);
    act(() => store.set((prev) => ({ ...prev, r1: { ...prev.r1, error: "boom" } })));
    expect(view.result.current.error).toBe(true);
    act(() => store.set({}));
    expect(view.result.current).toBeNull();
  });

  it("keeps the set of streaming profiles while their text streams and changes it when one joins", () => {
    const store = createTurnsStore();
    store.set({ r1: TURN });
    const { view, renders } = counted(() => usePendingProfiles(store, "local"));
    const before = renders();
    const first = view.result.current;
    stream(store, 20);
    expect(renders()).toBe(before);
    expect(view.result.current).toBe(first);
    act(() => store.set((prev) => ({ ...prev, r2: { ...TURN, requestId: "r2", profile: "scout" }, r3: { ...TURN, requestId: "r3", profile: "far", connectionId: "remote" } })));
    expect([...view.result.current].sort()).toEqual(["doc", "scout"]);
  });

  it("hands the transcript the whole turn on every change", () => {
    const store = createTurnsStore();
    store.set({ r1: TURN });
    const { view } = counted(() => usePendingTurn(store, SCOPE));
    stream(store, 3);
    expect(view.result.current.assistantPreview).toBe("xxx");
  });

  it("reads nothing without a store", () => {
    const { view } = counted(() => usePendingTurn(null, SCOPE));
    expect(view.result.current).toBeNull();
  });
});
