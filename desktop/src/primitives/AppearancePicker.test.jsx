import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { SHAPE_IDS } from "../../../common/shapes.mjs";
import { ACCENTS } from "../../../common/accents.mjs";
import { SHAPE_ORDER } from "../../../common/agentMarks.mjs";
import AppearancePicker from "./AppearancePicker.jsx";

afterEach(cleanup);

const open = (props = {}) => {
  const onChange = vi.fn();
  render(<AppearancePicker shape="bell" accent="#3899e2" onChange={onChange} {...props} />);
  fireEvent.click(screen.getByRole("button", { name: new RegExp(props.shape ?? "bell") }));
  return onChange;
};

describe("AppearancePicker", () => {
  it("names the colour and the shape on its trigger, closed until clicked", () => {
    const onChange = vi.fn();
    render(<AppearancePicker shape="bell" accent="#3899e2" onChange={onChange} />);
    expect(screen.getByRole("button", { name: "blue bell" })).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText("Reset to round")).toBeNull();
  });

  it("reads a legacy fold id as the round, never as its old shape", () => {
    render(<AppearancePicker shape="shield" accent="#3899e2" onChange={vi.fn()} />);
    expect(screen.getByRole("button", { name: "blue round" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "blue bell" })).toBeNull();
  });

  it("falls back to the amber round for a profile with neither", () => {
    render(<AppearancePicker onChange={vi.fn()} />);
    expect(screen.getByRole("button", { name: "amber round" })).toBeInTheDocument();
  });

  it("offers the twelve shapes under their shape names and the twelve colours", () => {
    open();
    for (const id of SHAPE_IDS) expect(screen.getByRole("button", { name: id })).toBeInTheDocument();
    expect(SHAPE_IDS).toEqual(SHAPE_ORDER);
    expect(screen.getByText("Shape")).toBeInTheDocument();
    for (const [name, hex] of ACCENTS) expect(screen.getByRole("button", { name: `${name} ${hex}` })).toBeInTheDocument();
    expect(SHAPE_IDS).toHaveLength(12);
    expect(ACCENTS).toHaveLength(12);
  });

  it("marks the current shape and colour as pressed, and nothing else", () => {
    open();
    const pressed = screen.getAllByRole("button", { pressed: true }).map((b) => b.getAttribute("aria-label"));
    expect(pressed.sort()).toEqual(["bell", "blue #3899e2"]);
  });

  it("marks the nearest swatch for a free-form accent", () => {
    open({ accent: "#3a9ae3" });
    expect(screen.getByRole("button", { name: "blue #3899e2" })).toHaveAttribute("aria-pressed", "true");
  });

  it("picking a shape saves its shape name and changes nothing else", () => {
    const onChange = open();
    fireEvent.click(screen.getByRole("button", { name: "heart" }));
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange).toHaveBeenCalledWith({ shape: "heart" });
  });

  it("picking a colour changes only the accent and mirrors it in the hex field", () => {
    const onChange = open();
    fireEvent.click(screen.getByRole("button", { name: "rose #f36a8a" }));
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange).toHaveBeenCalledWith({ accent: "#f36a8a" });
    expect(screen.getByPlaceholderText("#hex")).toHaveValue("#f36a8a");
  });

  it("resets to the round shape, saved by name, and leaves the colour alone", () => {
    const onChange = open();
    fireEvent.click(screen.getByRole("button", { name: "Reset to round" }));
    expect(onChange).toHaveBeenCalledWith({ shape: "round" });
    expect(onChange.mock.calls[0][0]).not.toHaveProperty("accent");
  });

  it("previews the pair by name, without its config values", () => {
    open();
    expect(screen.getByText("Blue bell")).toBeInTheDocument();
    expect(screen.queryByText(/shape: /)).toBeNull();
  });

  const team = [
    { name: "default", shape: "twin", accent: "var(--accent)" },
    { name: "doc", shape: "squircle", accent: "#3899e2" },
    { name: "otto", shape: "heart", accent: "#3ac9f3" },
  ];

  it("shows the pick in its place among the other profiles, as one image", () => {
    open({ profileName: "otto", team, shape: "bell", accent: "#3ac9f3" });
    const row = screen.getByRole("img", { name: "With your other profiles: alpi, doc, otto (this one)" });
    expect([...row.querySelectorAll("[data-shape]")].map((el) => el.dataset.shape)).toEqual(["twin", "squircle", "bell"]);
    expect([...row.children].map((el) => el.hasAttribute("data-mine"))).toEqual([false, false, true]);
    expect(row.querySelector("[data-live]")).toBeNull();
    expect(screen.getByRole("status")).toBeEmptyDOMElement();
  });

  it("names the profile a pick is easy to mix up with, or the one it repeats", () => {
    open({ profileName: "otto", team, shape: "squircle", accent: "#3ac9f3" });
    expect(screen.getByRole("status")).toHaveTextContent("Easy to mix up with doc: same shape, close colour.");
    cleanup();
    render(<AppearancePicker profileName="otto" team={team} shape="squircle" accent="#3899e2" />);
    fireEvent.click(screen.getByRole("button", { name: "blue squircle" }));
    expect(screen.getByText("doc").parentElement).toHaveTextContent("Same look as doc.");
  });

  it("has no line-up when only the default profile is beside it", () => {
    open({ profileName: "otto", team: [team[0], team[2]] });
    expect(screen.queryByText("With your other profiles")).toBeNull();
  });

  it("commits a valid hex and explains an invalid one without committing it", () => {
    const onChange = open();
    const input = screen.getByPlaceholderText("#hex");
    fireEvent.change(input, { target: { value: "#12" } });
    expect(screen.getByText("must be 6-digit #hex")).toBeInTheDocument();
    expect(onChange).not.toHaveBeenCalled();
    fireEvent.change(input, { target: { value: "#123abc" } });
    expect(screen.queryByText("must be 6-digit #hex")).toBeNull();
    expect(onChange).toHaveBeenCalledWith({ accent: "#123abc" }, { typed: true });
  });

  it("closes on Escape", () => {
    open();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByText("Reset to round")).toBeNull();
  });

  it("lays the twelve colours out like the shapes: a six-column grid of the same 42 px tiles", async () => {
    const { readFileSync } = await import("node:fs");
    const { join } = await import("node:path");
    const css = readFileSync(join(import.meta.dirname, "AppearancePicker.module.css"), "utf8");
    const block = (selector) => css.match(new RegExp(`${selector.replace(".", "\\.")}\\s*\\{([^}]*)\\}`))[1];
    expect(block(".colours")).toContain("repeat(6, 1fr)");
    expect(block(".objects")).toContain("repeat(6, 1fr)");
    expect(block(".colours .colour")).toContain("width: 42px");
    expect(block(".objects .object")).toContain("width: 42px");
  });
});
