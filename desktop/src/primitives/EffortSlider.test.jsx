import { describe, it, expect, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { join } from "node:path";

import EffortSlider from "./EffortSlider.jsx";

const LEVELS = ["low", "medium", "high", "xhigh", "max"];
const css = readFileSync(join(import.meta.dirname, "EffortSlider.module.css"), "utf8");

function track(width = 200) {
  const slider = screen.getByRole("slider");
  slider.getBoundingClientRect = () => ({ left: 100, width, top: 0, height: 28, right: 100 + width, bottom: 28 });
  return slider;
}

describe("EffortSlider", () => {
  it("saves the stop nearest to where the track is pressed and released", () => {
    const onChange = vi.fn();
    render(<EffortSlider value="low" levels={LEVELS} onChange={onChange} />);
    const slider = track();
    fireEvent.pointerDown(slider, { clientX: 150, button: 0, buttons: 1, pointerId: 1 });
    fireEvent.pointerMove(slider, { clientX: 280, buttons: 1, pointerId: 1 });
    expect(screen.getByText("Max")).toBeInTheDocument();
    fireEvent.pointerUp(slider, { clientX: 252, pointerId: 1 });
    expect(onChange).toHaveBeenCalledWith("xhigh");
  });

  it("does not save when the press lands on the current level", () => {
    const onChange = vi.fn();
    render(<EffortSlider value="medium" levels={LEVELS} onChange={onChange} />);
    const slider = track();
    fireEvent.pointerDown(slider, { clientX: 150, pointerId: 1 });
    fireEvent.pointerUp(slider, { clientX: 150, pointerId: 1 });
    expect(onChange).not.toHaveBeenCalled();
  });

  it("steps with the arrow keys, jumps with Home and End, and leaves Up and Down to the menu", () => {
    const onChange = vi.fn();
    const onMenuKey = vi.fn();
    render(<div onKeyDown={onMenuKey}><EffortSlider value="high" levels={LEVELS} onChange={onChange} /></div>);
    const slider = screen.getByRole("slider");
    fireEvent.keyDown(slider, { key: "ArrowRight" });
    expect(onChange).toHaveBeenLastCalledWith("xhigh");
    fireEvent.keyDown(slider, { key: "Home" });
    expect(onChange).toHaveBeenLastCalledWith("low");
    fireEvent.keyDown(slider, { key: "End" });
    expect(onChange).toHaveBeenLastCalledWith("max");
    expect(onMenuKey).not.toHaveBeenCalled();
    fireEvent.keyDown(slider, { key: "ArrowDown" });
    expect(onMenuKey).toHaveBeenCalledTimes(1);
  });

  it("starts an unset effort at the first stop and never jumps to Max going down", () => {
    const onChange = vi.fn();
    render(<EffortSlider value="" levels={LEVELS} onChange={onChange} />);
    const slider = screen.getByRole("slider");
    expect(slider).not.toHaveAttribute("aria-valuenow");
    fireEvent.keyDown(slider, { key: "ArrowLeft" });
    expect(onChange).not.toHaveBeenCalled();
    fireEvent.keyDown(slider, { key: "ArrowRight" });
    expect(onChange).toHaveBeenLastCalledWith("low");
  });

  it("ignores a right-click and a hover after the press, and keeps focus on the track after Use default", () => {
    const onChange = vi.fn();
    render(<EffortSlider value="low" levels={LEVELS} onChange={onChange} />);
    const slider = track();
    fireEvent.pointerDown(slider, { clientX: 280, button: 2, pointerId: 1 });
    fireEvent.pointerUp(slider, { clientX: 280, button: 2, pointerId: 1 });
    expect(onChange).not.toHaveBeenCalled();
    fireEvent.pointerDown(slider, { clientX: 100, button: 0, buttons: 1, pointerId: 1 });
    fireEvent.pointerMove(slider, { clientX: 280, buttons: 0, pointerId: 1 });
    expect(screen.getByText("Low")).toBeInTheDocument();
    fireEvent.pointerCancel(slider);
    fireEvent.click(screen.getByRole("button", { name: "Use default" }));
    expect(onChange).toHaveBeenLastCalledWith("");
    expect(document.activeElement).toBe(slider);
  });

  it("fills the track in the given accent and draws no thumb while unset", () => {
    const { container, rerender } = render(<EffortSlider value="" levels={LEVELS} accent="#3b82f6" onChange={() => {}} />);
    expect(screen.getByRole("slider").style.getPropertyValue("--c")).toBe("#3b82f6");
    expect(container.querySelectorAll('[class*="thumb"]')).toHaveLength(0);
    rerender(<EffortSlider value="high" levels={LEVELS} accent="#3b82f6" onChange={() => {}} />);
    expect(container.querySelectorAll('[class*="thumb"]')).toHaveLength(1);
    expect(css).toMatch(/\.fill\s*\{[^}]*background:\s*var\(--c, var\(--accent\)\)/);
    expect(css).toMatch(/prefers-reduced-motion: reduce[\s\S]*\.thumb\s*\{\s*transition:\s*none/);
    expect(css).toMatch(/\.thumb\s*\{[^}]*background:\s*var\(--bg-pane\)/);
  });
});
