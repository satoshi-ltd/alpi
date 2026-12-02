import { afterEach, describe, expect, it, vi } from "vitest";
import { act, renderHook } from "@testing-library/react";

let listener = null;
const state = { current: "active" };
vi.mock("react-native", () => ({
  AppState: {
    get currentState() { return state.current; },
    addEventListener: (_type, cb) => {
      listener = cb;
      return { remove: () => { listener = null; } };
    },
  },
}));

const { useScreenInterval } = await import("./appActive.js");

function move(next) {
  state.current = next;
  act(() => listener?.(next));
}

afterEach(() => {
  vi.useRealTimers();
  state.current = "active";
});

describe("useScreenInterval", () => {
  it("ticks while the app is on screen, stops in the background and catches up on return", () => {
    vi.useFakeTimers();
    const tick = vi.fn();
    renderHook(() => useScreenInterval(tick, 1000));
    act(() => { vi.advanceTimersByTime(3000); });
    expect(tick).toHaveBeenCalledTimes(3);

    move("background");
    act(() => { vi.advanceTimersByTime(60000); });
    expect(tick).toHaveBeenCalledTimes(3);

    move("active");
    expect(tick).toHaveBeenCalledTimes(4);
    act(() => { vi.advanceTimersByTime(2000); });
    expect(tick).toHaveBeenCalledTimes(6);
  });

  it("does not tick while it is switched off", () => {
    vi.useFakeTimers();
    const tick = vi.fn();
    const view = renderHook(({ on }) => useScreenInterval(tick, 1000, on), { initialProps: { on: false } });
    act(() => { vi.advanceTimersByTime(5000); });
    expect(tick).not.toHaveBeenCalled();
    view.rerender({ on: true });
    act(() => { vi.advanceTimersByTime(2000); });
    expect(tick).toHaveBeenCalledTimes(2);
  });
});
