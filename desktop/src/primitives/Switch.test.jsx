import { describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { Switch } from "./index.js";

const sw = () => screen.getByRole("switch", { name: "Sandbox" });
const later = () => { const p = {}; p.promise = new Promise((res, rej) => { p.res = res; p.rej = rej; }); return p; };

describe("Switch", () => {
  it("moves at once, asks with the new value and ignores a second click while it waits", async () => {
    const answer = later();
    const onChange = vi.fn(() => answer.promise);
    render(<Switch label="Sandbox" onChange={onChange} />);
    fireEvent.click(sw());
    expect(sw()).toHaveAttribute("aria-checked", "true");
    fireEvent.click(sw());
    expect(onChange.mock.calls).toEqual([[true]]);
    await act(async () => answer.res(true));
    expect(sw()).toHaveAttribute("aria-checked", "true");
    expect(sw()).not.toHaveAttribute("aria-busy");
  });

  it.each([["answers false", (a) => a.res(false)], ["rejects", (a) => a.rej(new Error("no"))]])("returns when the change %s", async (_name, end) => {
    const answer = later();
    render(<Switch on label="Sandbox" onChange={() => answer.promise} />);
    fireEvent.click(sw());
    expect(sw()).toHaveAttribute("aria-checked", "false");
    await act(async () => end(answer));
    expect(sw()).toHaveAttribute("aria-checked", "true");
  });

  it("returns to the saved value when that changed while it waited", async () => {
    const answer = later();
    const { rerender } = render(<Switch label="Sandbox" onChange={() => answer.promise} />);
    fireEvent.click(sw());
    rerender(<Switch on label="Sandbox" onChange={() => answer.promise} />);
    await act(async () => answer.rej(new Error("no")));
    expect(sw()).toHaveAttribute("aria-checked", "true");
  });

  it("follows the saved value and does nothing while disabled", () => {
    const onChange = vi.fn();
    const { rerender } = render(<Switch label="Sandbox" onChange={onChange} />);
    rerender(<Switch on disabled label="Sandbox" onChange={onChange} />);
    expect(sw()).toHaveAttribute("aria-checked", "true");
    fireEvent.click(sw());
    expect(onChange).not.toHaveBeenCalled();
  });

  it("is 40 by 24, a native button, and keeps the shared focus ring", () => {
    const css = readFileSync("src/primitives/Switch.module.css", "utf8");
    expect(css).toMatch(/width: 40px;\s*height: 24px;/);
    expect(css).not.toMatch(/outline/);
    render(<Switch label="Sandbox" />);
    expect(sw().tagName).toBe("BUTTON");
  });
});
