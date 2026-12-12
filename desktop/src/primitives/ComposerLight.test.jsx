import { act, cleanup, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { COMPOSER_LIGHT } from "../../../common/composerLight.mjs";
import { LIFTS } from "../../../common/lift.mjs";
import { _resetWindowFocus } from "../lib/windowFocus.js";
import ComposerLight from "./ComposerLight.jsx";

const BLUE = "#3899e2";
const lightEl = (container) => container.querySelector("[data-composer-light]");
const rects = (container) => [...container.querySelectorAll("rect")];

function reduceMotion(on) {
  window.matchMedia = vi.fn().mockImplementation((query) => ({ matches: on && query.includes("reduce"), media: query, addEventListener() {}, removeEventListener() {} }));
}

beforeEach(() => {
  vi.useFakeTimers();
  reduceMotion(false);
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  _resetWindowFocus();
});

describe("ComposerLight", () => {
  it("draws nothing when no light is asked for", () => {
    const { container } = render(<ComposerLight light={null} accent={BLUE} />);
    expect(lightEl(container)).toBeNull();
  });

  it("is hidden from assistive tech and never takes a click", () => {
    const { container } = render(<ComposerLight light={{ kind: "travel", warm: false }} accent={BLUE} />);
    expect(lightEl(container).getAttribute("aria-hidden")).toBe("true");
  });

  it("draws a track and a travelling arc, with its glow, while a turn runs", () => {
    const { container } = render(<ComposerLight light={{ kind: "travel", warm: false }} accent={BLUE} />);
    expect(lightEl(container).dataset.composerLight).toBe("travel");
    const all = rects(container);
    expect(all).toHaveLength(3);
    expect(all.filter((r) => r.getAttribute("stroke-dasharray"))).toHaveLength(2);
    expect(all[0].getAttribute("stroke-dasharray")).toBeNull();
    expect(all.every((r) => r.getAttribute("pathLength") === "100")).toBe(true);
    expect(all[1].getAttribute("stroke-dasharray")).toBe(`${COMPOSER_LIGHT.arc * 100} ${100 - COMPOSER_LIGHT.arc * 100}`);
  });

  it("draws one full ring for listening and for a waiting question", () => {
    const { container, rerender } = render(<ComposerLight light={{ kind: "breathe", warm: false }} accent={BLUE} />);
    expect(rects(container)).toHaveLength(1);
    expect(lightEl(container).dataset.composerLight).toBe("breathe");
    rerender(<ComposerLight light={{ kind: "steady", warm: true }} accent={BLUE} />);
    expect(rects(container)).toHaveLength(1);
    expect(lightEl(container).dataset.warm).toBe("true");
  });

  it("hands the stylesheet both themes' tones for the profile's accent, and the warning tones for a question", () => {
    const { container, rerender } = render(<ComposerLight light={{ kind: "travel", warm: false }} accent={BLUE} />);
    const style = lightEl(container).style;
    expect(style.getPropertyValue("--light-core-light")).toBe("#3590d4");
    expect(style.getPropertyValue("--light-core-dark")).toBe(LIFTS[BLUE]);
    expect(style.getPropertyValue("--light-wash-light")).toBe(LIFTS[BLUE]);
    rerender(<ComposerLight light={{ kind: "steady", warm: true }} accent={BLUE} />);
    expect(lightEl(container).style.getPropertyValue("--light-core-light")).toBe("#b3470e");
    expect(lightEl(container).style.getPropertyValue("--light-core-dark")).toBe("#e08a3c");
  });

  it("stays neutral for a profile with no accent", () => {
    const { container } = render(<ComposerLight light={{ kind: "travel", warm: false }} accent={null} />);
    const style = lightEl(container).style;
    expect(style.getPropertyValue("--light-core-light")).toBe("#454545");
    expect(style.getPropertyValue("--light-core-dark")).toBe("#b4b4b4");
  });

  it("shows the still form under reduce motion: a full ring, no travel, no breathing, and no fade on the way out", () => {
    reduceMotion(true);
    const { container, rerender } = render(<ComposerLight light={{ kind: "travel", warm: false }} accent={BLUE} />);
    expect(rects(container)).toHaveLength(1);
    expect(rects(container)[0].getAttribute("stroke-dasharray")).toBeNull();
    rerender(<ComposerLight light={{ kind: "breathe", warm: false }} accent={BLUE} />);
    expect(rects(container)).toHaveLength(1);
    rerender(<ComposerLight light={null} accent={BLUE} />);
    expect(lightEl(container)).toBeNull();
  });

  it("shows the still form while the window is in the background and resumes when it comes back", () => {
    const { container } = render(<ComposerLight light={{ kind: "travel", warm: false }} accent={BLUE} />);
    expect(rects(container)).toHaveLength(3);
    act(() => { window.dispatchEvent(new Event("blur")); });
    expect(rects(container)).toHaveLength(1);
    act(() => { window.dispatchEvent(new Event("focus")); });
    expect(rects(container)).toHaveLength(3);
  });

  it("leaves at once, with no fade, while the window is in the background", () => {
    const { container, rerender } = render(<ComposerLight light={{ kind: "travel", warm: false }} accent={BLUE} />);
    act(() => { window.dispatchEvent(new Event("blur")); });
    rerender(<ComposerLight light={null} accent={BLUE} />);
    expect(lightEl(container)).toBeNull();
  });

  it("appears already in place, with no fade, while the window is in the background", () => {
    const { container, rerender } = render(<ComposerLight light={null} accent={BLUE} />);
    act(() => { window.dispatchEvent(new Event("blur")); });
    rerender(<ComposerLight light={{ kind: "steady", warm: false }} accent={BLUE} />);
    expect(lightEl(container).dataset.still).toBe("true");
  });

  it("fades out over the exit time when the turn ends, then leaves the tree", () => {
    const { container, rerender } = render(<ComposerLight light={{ kind: "travel", warm: false }} accent={BLUE} />);
    rerender(<ComposerLight light={null} accent={BLUE} />);
    expect(lightEl(container).dataset.leaving).toBe("true");
    expect(lightEl(container).dataset.composerLight).toBe("travel");
    act(() => { vi.advanceTimersByTime(COMPOSER_LIGHT.exitMs - 1); });
    expect(lightEl(container)).not.toBeNull();
    act(() => { vi.advanceTimersByTime(2); });
    expect(lightEl(container)).toBeNull();
  });

  it("does not fade out when the light comes straight back", () => {
    const { container, rerender } = render(<ComposerLight light={{ kind: "travel", warm: false }} accent={BLUE} />);
    rerender(<ComposerLight light={null} accent={BLUE} />);
    rerender(<ComposerLight light={{ kind: "steady", warm: true }} accent={BLUE} />);
    act(() => { vi.advanceTimersByTime(COMPOSER_LIGHT.exitMs * 3); });
    expect(lightEl(container).dataset.composerLight).toBe("steady");
    expect(lightEl(container).dataset.leaving).toBeUndefined();
  });
});
