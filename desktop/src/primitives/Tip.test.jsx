import { readFileSync } from "node:fs";
import { join } from "node:path";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import Tip from "./Tip.jsx";

describe("Tip", () => {
  it("hides the escaping tooltip once a menu trigger is pressed", () => {
    render(<Tip text="Sessions — switch" escape><button type="button" aria-haspopup="menu">Sessions</button></Tip>);
    const wrap = screen.getByRole("button").parentElement;
    fireEvent.mouseEnter(wrap);
    expect(screen.getByText("Sessions — switch")).toBeTruthy();
    fireEvent.pointerDown(screen.getByRole("button"));
    expect(screen.queryByText("Sessions — switch")).toBeNull();
  });

  it("keeps a plain button's tooltip on press, so a Copied confirmation still shows", () => {
    const { rerender } = render(<Tip text="Copy" escape><button type="button">copy</button></Tip>);
    fireEvent.mouseEnter(screen.getByRole("button").parentElement);
    fireEvent.pointerDown(screen.getByRole("button"));
    rerender(<Tip text="Copied" escape><button type="button">copy</button></Tip>);
    expect(screen.getByText("Copied")).toBeTruthy();
  });

  it("does not show the escaping tooltip over its own open menu", () => {
    render(<Tip text="Model" escape><button type="button" aria-expanded="true">gpt</button></Tip>);
    fireEvent.mouseEnter(screen.getByRole("button").parentElement);
    expect(screen.queryByText("Model")).toBeNull();
  });

  it("hides the inline tooltip while its trigger's menu is open", () => {
    const css = readFileSync(join(import.meta.dirname, "..", "styles/design-system.css"), "utf8");
    expect(css).toMatch(/\.ds-tip:has\(\[aria-expanded="true"\]\) > \.ds-tip-body \{ opacity: 0; \}/);
    expect(css.indexOf('.ds-tip:has([aria-expanded="true"])')).toBeGreaterThan(css.indexOf(".ds-tip:hover > .ds-tip-body {"));
  });
});
