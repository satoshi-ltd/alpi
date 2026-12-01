import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";

import { ReasoningEffortField } from "./ReasoningEffortField.jsx";

describe("ReasoningEffortField", () => {
  it("is the composer's slider, not a menu: it shows the level and steps with the arrow keys", () => {
    const onChange = vi.fn();
    render(<ReasoningEffortField value="medium" onChange={onChange} />);
    const slider = screen.getByRole("slider", { name: "Reasoning" });
    expect(slider).toHaveAttribute("aria-valuetext", "Medium");
    expect(screen.queryByRole("menuitemradio")).toBeNull();
    fireEvent.keyDown(slider, { key: "ArrowRight" });
    expect(onChange).toHaveBeenCalledWith("high");
  });

  it("offers every level the daemon sends and shows a stored max by its name", () => {
    const onChange = vi.fn();
    render(<ReasoningEffortField value="max" levels={["low", "medium", "high", "xhigh", "max"]} onChange={onChange} />);
    const slider = screen.getByRole("slider");
    expect(slider).toHaveAttribute("aria-valuemax", "4");
    expect(slider).toHaveAttribute("aria-valuetext", "Max");
    fireEvent.keyDown(slider, { key: "ArrowLeft" });
    expect(onChange).toHaveBeenCalledWith("xhigh");
  });

  it("clears back to the provider's default with Use default", () => {
    const onChange = vi.fn();
    render(<ReasoningEffortField value="high" onChange={onChange} />);
    fireEvent.click(screen.getByRole("button", { name: "Use default" }));
    expect(onChange).toHaveBeenCalledWith("");
  });

  it("names the slider after its row and paints it in the profile's colour", () => {
    render(<ReasoningEffortField value="low" label="Fast reasoning" accent="#3899e2" levels={["low", "high", "max"]} onChange={() => {}} />);
    const slider = screen.getByRole("slider", { name: "Fast reasoning" });
    expect(slider.style.getPropertyValue("--c")).toBe("#3899e2");
  });

  it("sits flush in the settings row instead of carrying the menu's padding", () => {
    render(<ReasoningEffortField value="" onChange={() => {}} />);
    expect(screen.getByRole("slider").parentElement.className).toMatch(/flush/);
  });
});
