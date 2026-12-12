import { act, cleanup, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { WAKE_ASK_MS, WAKE_KEYS, WAKE_MS } from "../../../common/markWake.mjs";
import { _resetWindowFocus } from "../lib/windowFocus.js";
import Fold from "./Fold.jsx";

const mark = (container) => container.querySelector("[data-mark]");
const wake = (container) => mark(container).dataset.wake;
const begin = vi.fn();

function reduceMotion(on) {
  window.matchMedia = vi.fn().mockImplementation((query) => ({ matches: on && query.includes("reduce"), media: query, addEventListener() {}, removeEventListener() {} }));
}

beforeEach(() => {
  vi.useFakeTimers();
  reduceMotion(false);
  begin.mockClear();
  window.SVGElement.prototype.beginElement = begin;
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  _resetWindowFocus();
  delete window.SVGElement.prototype.beginElement;
});

describe("Fold wake", () => {
  it("wakes a profile that goes from paused to idle: the outline fades as the body fills and the eyes open", () => {
    const { container, rerender } = render(<Fold shape="bell" color="#3899e2" size={32} state="paused" />);
    expect(wake(container)).toBeUndefined();
    rerender(<Fold shape="bell" color="#3899e2" size={32} state="idle" />);
    expect(wake(container)).toBe("paused");
    expect(container.querySelector("[data-wake-ring]")).not.toBeNull();
    expect(container.querySelector("[data-body]").getAttribute("opacity")).toBe("0");
    expect(container.querySelectorAll("[data-wake-eyes]")).toHaveLength(2);
    expect(begin).toHaveBeenCalledTimes(8);
  });

  it("morphs each eye through every key of the sequence over the wake time, on the shared spline", () => {
    const { container, rerender } = render(<Fold shape="bell" color="#3899e2" size={72} state="paused" />);
    rerender(<Fold shape="bell" color="#3899e2" size={72} state="idle" />);
    const eye = container.querySelector("[data-wake-eyes='white'] path animate");
    expect(eye.getAttribute("values").split(";")).toHaveLength(WAKE_KEYS.length);
    expect(eye.getAttribute("dur")).toBe(`${WAKE_MS / 1000}s`);
    expect(eye.getAttribute("keyTimes")).toBe(WAKE_KEYS.map((key) => key[0]).join(";"));
    expect(eye.getAttribute("fill")).toBe("freeze");
    expect(eye.getAttribute("keySplines").split(";")).toHaveLength(WAKE_KEYS.length - 1);
  });

  it("starts the neutral eyes visible and the paper eyes hidden, and swaps them as the body fills", () => {
    const { container, rerender } = render(<Fold shape="bell" color="#3899e2" size={32} state="paused" />);
    rerender(<Fold shape="bell" color="#3899e2" size={32} state="idle" />);
    expect(container.querySelector("[data-wake-eyes='neutral']").getAttribute("opacity")).toBe("1");
    expect(container.querySelector("[data-wake-eyes='white']").getAttribute("opacity")).toBe("0");
    expect(container.querySelector("[data-wake-eyes='white'] > animate").getAttribute("values")).toBe("0;0;1");
    expect(container.querySelector("[data-wake-eyes='neutral'] > animate").getAttribute("values")).toBe("1;1;0");
  });

  it("draws the wake eyes with the same parallax of the held turn as the idle eyes they hand over to", () => {
    const rest = render(<Fold shape="bell" color="#3899e2" size={72} state="idle" />);
    const held = rest.container.querySelector("[data-body] ~ g").style.transform;
    expect(held).toMatch(/translate\(.+\) scale\(.+\)/);
    rest.unmount();
    const { container } = render(<Fold shape="bell" color="#3899e2" size={72} wake />);
    for (const layer of ["neutral", "white"]) expect(container.querySelector(`[data-wake-eyes='${layer}']`).style.transform).toBe(held);
  });

  it("hands over to the idle mark when the wake is over", () => {
    const { container, rerender } = render(<Fold shape="bell" color="#3899e2" size={32} state="paused" />);
    rerender(<Fold shape="bell" color="#3899e2" size={32} state="idle" />);
    act(() => { vi.advanceTimersByTime(WAKE_MS + 100); });
    expect(wake(container)).toBeUndefined();
    expect(container.querySelector("[data-wake-ring]")).toBeNull();
    expect(container.querySelector("[data-body]").getAttribute("opacity")).toBeNull();
    expect(container.querySelectorAll("[data-eye]").length).toBe(2);
  });

  it("draws a profile that is born from nothing: no outline, the body rises, the same eyes", () => {
    const { container } = render(<Fold shape="clover" color="#9b5ad9" size={72} wake />);
    expect(wake(container)).toBe("born");
    expect(container.querySelector("[data-wake-ring]")).toBeNull();
    expect(container.querySelector("[data-body]").getAttribute("opacity")).toBe("0");
    expect(begin).toHaveBeenCalledTimes(7);
  });

  it("wakes Twin the same way", () => {
    const { container } = render(<Fold shape="twin" size={72} wake />);
    expect(wake(container)).toBe("born");
  });

  it("does not wake without being asked: a plain idle mark, and idle to idle", () => {
    const { container, rerender } = render(<Fold shape="bell" color="#3899e2" size={72} state="idle" />);
    expect(wake(container)).toBeUndefined();
    rerender(<Fold shape="bell" color="#3899e2" size={72} state="idle" pulse={false} />);
    expect(wake(container)).toBeUndefined();
  });

  it("wakes only into idle: a paused mark that goes straight to working does not", () => {
    const { container, rerender } = render(<Fold shape="bell" color="#3899e2" size={72} state="paused" />);
    rerender(<Fold shape="bell" color="#3899e2" size={72} state="working" />);
    expect(wake(container)).toBeUndefined();
  });

  it("does not wake a mark that was not paused: working, needs or done going to idle", () => {
    for (const before of ["working", "needs", "done", "failed", "offline"]) {
      const { container, rerender, unmount } = render(<Fold shape="bell" color="#3899e2" size={72} state={before} />);
      rerender(<Fold shape="bell" color="#3899e2" size={72} state="idle" />);
      expect(wake(container)).toBeUndefined();
      unmount();
    }
  });

  it("never plays under reduce motion, below 20 px, on a still mark or in a background window", () => {
    reduceMotion(true);
    const reduced = render(<Fold shape="bell" color="#3899e2" size={72} wake />);
    expect(wake(reduced.container)).toBeUndefined();
    reduced.unmount();
    reduceMotion(false);
    const small = render(<Fold shape="bell" color="#3899e2" size={16} wake />);
    expect(wake(small.container)).toBeUndefined();
    small.unmount();
    const still = render(<Fold shape="bell" color="#3899e2" size={72} wake still />);
    expect(wake(still.container)).toBeUndefined();
    still.unmount();
    const view = render(<Fold shape="bell" color="#3899e2" size={72} state="paused" />);
    act(() => { window.dispatchEvent(new Event("blur")); });
    view.rerender(<Fold shape="bell" color="#3899e2" size={72} state="idle" />);
    expect(wake(view.container)).toBeUndefined();
  });

  it("leaves the wake at once if the mark moves on to another state meanwhile", () => {
    const { container, rerender } = render(<Fold shape="bell" color="#3899e2" size={72} state="paused" />);
    rerender(<Fold shape="bell" color="#3899e2" size={72} state="idle" />);
    expect(wake(container)).toBe("paused");
    rerender(<Fold shape="bell" color="#3899e2" size={72} state="needs" />);
    expect(wake(container)).toBeUndefined();
  });

  it("wakes again the next time it is resumed", () => {
    const { container, rerender } = render(<Fold shape="bell" color="#3899e2" size={72} state="paused" />);
    rerender(<Fold shape="bell" color="#3899e2" size={72} state="idle" />);
    act(() => { vi.advanceTimersByTime(WAKE_MS + 100); });
    rerender(<Fold shape="bell" color="#3899e2" size={72} state="paused" />);
    rerender(<Fold shape="bell" color="#3899e2" size={72} state="idle" />);
    expect(wake(container)).toBe("paused");
  });

  it("holds the turn still during the wake and starts the idle loops from their first frame when it ends", () => {
    const { container, rerender } = render(<Fold shape="bell" color="#3899e2" size={72} seed="doc" state="paused" />);
    rerender(<Fold shape="bell" color="#3899e2" size={72} seed="doc" state="idle" />);
    const svg = container.querySelector("svg");
    expect(svg.getAttribute("class") ?? "").not.toMatch(/vt-turn/);
    expect(container.querySelector(".am-a")).toBeNull();
    act(() => { vi.advanceTimersByTime(WAKE_MS + 100); });
    expect(svg.getAttribute("class")).toMatch(/vt-turn-idle/);
    expect(svg.style.getPropertyValue("--d")).toBe("0s");
    expect(container.querySelector("[data-eye] animate").getAttribute("begin")).toBe("0s");
  });

  it("keeps the seeded phase for a mark that never woke", () => {
    const { container } = render(<Fold shape="bell" color="#3899e2" size={72} seed="doc" state="idle" />);
    expect(container.querySelector("svg").style.getPropertyValue("--d")).not.toBe("0s");
  });

  it("restarts the clock when a second resume lands inside the first wake", () => {
    const { container, rerender } = render(<Fold shape="bell" color="#3899e2" size={72} state="paused" />);
    rerender(<Fold shape="bell" color="#3899e2" size={72} state="idle" />);
    act(() => { vi.advanceTimersByTime(200); });
    rerender(<Fold shape="bell" color="#3899e2" size={72} state="paused" />);
    expect(wake(container)).toBeUndefined();
    act(() => { vi.advanceTimersByTime(100); });
    rerender(<Fold shape="bell" color="#3899e2" size={72} state="idle" />);
    expect(wake(container)).toBe("paused");
    act(() => { vi.advanceTimersByTime(WAKE_MS - 20); });
    expect(wake(container)).toBe("paused");
    act(() => { vi.advanceTimersByTime(100); });
    expect(wake(container)).toBeUndefined();
  });

  it("plays once for a born mark that is first drawn paused and then resumed", () => {
    const { container, rerender } = render(<Fold shape="bell" color="#3899e2" size={72} state="paused" wake />);
    expect(wake(container)).toBeUndefined();
    rerender(<Fold shape="bell" color="#3899e2" size={72} state="idle" wake />);
    expect(wake(container)).toBe("paused");
    act(() => { vi.advanceTimersByTime(WAKE_MS + 100); });
    expect(wake(container)).toBeUndefined();
    act(() => { vi.advanceTimersByTime(100); });
    expect(wake(container)).toBeUndefined();
  });

  it("wakes a born mark that was held back when it can play within the ask window, and not after it", () => {
    const early = render(<Fold shape="bell" color="#3899e2" size={72} wake still />);
    expect(wake(early.container)).toBeUndefined();
    act(() => { vi.advanceTimersByTime(WAKE_ASK_MS - 100); });
    early.rerender(<Fold shape="bell" color="#3899e2" size={72} wake />);
    expect(wake(early.container)).toBe("born");
    early.unmount();
    const late = render(<Fold shape="bell" color="#3899e2" size={72} wake still />);
    act(() => { vi.advanceTimersByTime(WAKE_ASK_MS + 100); });
    late.rerender(<Fold shape="bell" color="#3899e2" size={72} wake />);
    expect(wake(late.container)).toBeUndefined();
  });

  it("carries the gaze of a mark that follows the pointer onto the wake eyes", () => {
    const { container } = render(<Fold shape="bell" color="#3899e2" size={72} wake watch />);
    const eyes = container.querySelector("[data-wake-eyes='white'] > g");
    expect(eyes.style.transform).toMatch(/var\(--gx/);
  });
});
