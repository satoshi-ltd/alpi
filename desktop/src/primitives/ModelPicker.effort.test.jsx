import { describe, it, expect, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const openUrl = vi.hoisted(() => vi.fn(async () => {}));
vi.mock("@tauri-apps/plugin-opener", () => ({ openUrl }));

import ModelPicker from "./ModelPicker.jsx";

const css = readFileSync(join(import.meta.dirname, "ModelPicker.module.css"), "utf8");
const MODELS = { a: [{ id: "a/x", label: "x" }, { id: "a/y", label: "y" }] };

function mount(props = {}) {
  return render(<ModelPicker currentModel="a/x" models={MODELS} onPick={() => {}} {...props} />);
}

describe("ModelPicker effort", () => {
  it("caps the label with an ellipsis on the model", () => {
    expect(css).toMatch(/\.modelPickerLabel\s*\{[^}]*max-width:\s*200px/);
    expect(css).toMatch(/\.modelPickerLabelModel\s*\{[^}]*text-overflow:\s*ellipsis/);
  });

  it("keeps the effort out of the trigger, whatever the model supports", () => {
    const { unmount } = mount({ effort: "high", effortSupported: true });
    expect(screen.getByRole("button")).not.toHaveTextContent("high");
    unmount();
    mount({ effort: "high", effortSupported: false });
    expect(screen.getByRole("button")).not.toHaveTextContent("high");
  });

  it("holds an effort slider that names the level, applies on pick and stays open", () => {
    const onEffortChange = vi.fn();
    mount({ effort: "", effortSupported: true, onEffortChange });
    fireEvent.click(screen.getByRole("button"));
    const slider = screen.getByRole("slider", { name: "Reasoning effort" });
    expect(slider).toHaveAttribute("aria-valuetext", "Default");
    expect(slider).toHaveAttribute("aria-valuemax", "2");
    expect(screen.getByText("provider decides")).toBeInTheDocument();
    fireEvent.keyDown(slider, { key: "ArrowRight" });
    expect(onEffortChange).toHaveBeenCalledWith("low");
    expect(screen.getByRole("slider")).toBeInTheDocument();
  });

  it("offers one stop per level the daemon accepts and resets to the provider default", () => {
    const onEffortChange = vi.fn();
    mount({ effort: "max", effortSupported: true, effortLevels: ["low", "medium", "high", "xhigh", "max"], onEffortChange });
    fireEvent.click(screen.getByRole("button"));
    const slider = screen.getByRole("slider");
    expect(slider).toHaveAttribute("aria-valuemax", "4");
    expect(slider).toHaveAttribute("aria-valuenow", "4");
    expect(slider).toHaveAttribute("aria-valuetext", "Max");
    fireEvent.keyDown(slider, { key: "ArrowLeft" });
    expect(onEffortChange).toHaveBeenLastCalledWith("xhigh");
    fireEvent.click(screen.getByRole("button", { name: "Use default" }));
    expect(onEffortChange).toHaveBeenLastCalledWith("");
  });

  it("keeps the model options as listbox options and reaches the effort slider by arrow keys", () => {
    mount({ effort: "", effortSupported: true });
    fireEvent.click(screen.getByRole("button"));
    expect(screen.getAllByRole("option")).toHaveLength(2);
    const listbox = screen.getByRole("listbox");
    screen.getAllByRole("option")[1].focus();
    fireEvent.keyDown(screen.getAllByRole("option")[1], { key: "ArrowDown" });
    expect(document.activeElement).toBe(screen.getByRole("slider"));
    expect(listbox).toBeInTheDocument();
  });

  it("keeps the listbox to options and puts the effort slider outside it", () => {
    mount({ effort: "", effortSupported: true });
    fireEvent.click(screen.getByRole("button"));
    const listbox = screen.getByRole("listbox");
    for (const child of listbox.querySelectorAll("*")) {
      expect(["option", "group", "presentation", null]).toContain(child.getAttribute("role") ?? (child.tagName === "BUTTON" ? "button" : null));
    }
    expect(listbox.querySelector('[role="slider"]')).toBeNull();
    expect(screen.getByRole("slider")).toBeInTheDocument();
  });

  it("gates the effort row on the model picked when given a per-model check", () => {
    mount({ effort: "low", effortSupported: (id) => id === "a/x" });
    fireEvent.click(screen.getByRole("button"));
    expect(screen.getByRole("slider")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("option", { name: /y/ }));
    fireEvent.click(screen.getByRole("button"));
    expect(screen.queryByRole("slider")).toBeNull();
  });

  it("shows no effort row without support", () => {
    mount();
    fireEvent.click(screen.getByRole("button"));
    expect(screen.queryByRole("slider")).toBeNull();
  });
});

describe("a model on the ChatGPT plan", () => {
  const WITH_PLAN = { openai: [{ id: "openai/x", label: "x" }], "chatgpt-plan": [{ id: "chatgpt-plan/sol", label: "sol" }] };

  it("puts Manage usage at the right of the ChatGPT plan header, outside the listbox", () => {
    render(<ModelPicker currentModel="openai/x" models={WITH_PLAN} onPick={() => {}} />);
    fireEvent.click(screen.getByRole("button"));
    const listbox = screen.getByRole("listbox");
    expect(listbox.querySelector("[data-plan-eyebrow]").textContent).toBe("ChatGPT plan");
    const link = screen.getByText("Manage usage");
    expect(listbox.contains(link)).toBe(false);
    expect(link.closest("[class*=modelPickerList]")).not.toBeNull();
    expect(screen.queryByText("Using ChatGPT plan")).toBeNull();
    for (const child of listbox.querySelectorAll("*")) {
      expect(["option", "group", "presentation", null]).toContain(child.getAttribute("role") ?? (child.tagName === "BUTTON" ? "button" : null));
    }
    fireEvent.click(link);
    expect(openUrl).toHaveBeenCalledWith("https://chatgpt.com/settings/usage");
  });

  it("offers no usage link without a ChatGPT plan group", () => {
    render(<ModelPicker currentModel="openai/x" models={{ openai: WITH_PLAN.openai }} onPick={() => {}} />);
    fireEvent.click(screen.getByRole("button"));
    expect(screen.queryByText("Manage usage")).toBeNull();
  });
});

describe("model rows fit the menu", () => {
  it("fits the menu to its longest model between the medium and extra-large widths, never wrapping an id", () => {
    expect(css).toMatch(/\.modelPickerPop \{[^}]*width: max-content;[^}]*min-width: var\(--pop-md\);[^}]*max-width: var\(--pop-xl\)/);
    expect(css).toMatch(/\.modelPickerOptionLabel \{[^}]*white-space: nowrap;[^}]*text-overflow: ellipsis/);
    expect(css).toMatch(/\.modelPickerOptionBody \{[^}]*min-width: 0/);
  });
});
