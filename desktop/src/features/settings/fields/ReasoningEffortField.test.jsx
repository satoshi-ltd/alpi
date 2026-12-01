import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";

import { ReasoningEffortField } from "./ReasoningEffortField.jsx";

describe("ReasoningEffortField", () => {
  it("highlights the current effort in the menu and reports a new pick", () => {
    const onChange = vi.fn();
    render(<ReasoningEffortField value="medium" onChange={onChange} />);
    fireEvent.click(screen.getByRole("button", { name: "Medium" }));
    const rows = screen.getAllByRole("menuitemradio");
    const active = rows.filter((b) => b.getAttribute("aria-checked") === "true");
    expect(active.map((b) => b.textContent)).toEqual(["Mediumbalanced"]);
    expect(active[0].className).toMatch(/rowSelected/);
    fireEvent.click(screen.getByText("High"));
    expect(onChange).toHaveBeenCalledWith("high");
  });

  it("lists the levels the daemon sends and shows a stored max by its name", () => {
    const onChange = vi.fn();
    render(<ReasoningEffortField value="max" levels={["low", "medium", "high", "xhigh", "max"]} onChange={onChange} />);
    fireEvent.click(screen.getByRole("button", { name: "Max" }));
    expect(screen.getAllByRole("menuitemradio")).toHaveLength(6);
    fireEvent.click(screen.getByText("Extra high"));
    expect(onChange).toHaveBeenCalledWith("xhigh");
  });

  it("offers only low, medium and high without a level list", () => {
    render(<ReasoningEffortField value="" onChange={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: "Default" }));
    expect(screen.getAllByRole("menuitemradio")).toHaveLength(4);
    expect(screen.queryByText("Max")).toBeNull();
  });
});
