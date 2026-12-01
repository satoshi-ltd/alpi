import { renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { useSettled } from "./useSettled.js";

describe("useSettled", () => {
  it("stays unsettled until a load has started and finished", () => {
    const { result, rerender } = renderHook(({ loading }) => useSettled(loading), { initialProps: { loading: false } });
    expect(result.current).toBe(false);
    rerender({ loading: true });
    expect(result.current).toBe(false);
    rerender({ loading: false });
    expect(result.current).toBe(true);
  });

  it("stays settled through a later refresh, so an empty view does not flicker", () => {
    const { result, rerender } = renderHook(({ loading }) => useSettled(loading), { initialProps: { loading: true } });
    rerender({ loading: false });
    rerender({ loading: true });
    expect(result.current).toBe(true);
  });

  it("starts over when its key changes", () => {
    const { result, rerender } = renderHook(({ loading, key }) => useSettled(loading, key), { initialProps: { loading: true, key: "a" } });
    rerender({ loading: false, key: "a" });
    expect(result.current).toBe(true);
    rerender({ loading: false, key: "b" });
    expect(result.current).toBe(false);
  });
});
