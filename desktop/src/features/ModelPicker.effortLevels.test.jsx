import { describe, it, expect, vi } from "vitest";
import { render } from "@testing-library/react";

const seen = vi.hoisted(() => ({ props: null }));
vi.mock("@tauri-apps/api/core", () => ({ invoke: vi.fn(async () => []) }));
vi.mock("../primitives/ModelPicker.jsx", () => ({ default: (props) => { seen.props = props; return null; } }));

import ModelPicker from "./ModelPicker.jsx";

describe("ModelPicker wrapper", () => {
  it("forwards the effort levels to the picker it draws", () => {
    render(<ModelPicker profile="pulse" models={["a/x", "a/y"]} value="a/x" effortSupported effortLevels={["low", "high", "max"]} />);
    expect(seen.props.effortLevels).toEqual(["low", "high", "max"]);
  });
});

describe("composer picker row labels", () => {
  it("shows the model's own name, like the chat header, keeping the id only where two would read the same", async () => {
    const { shortLabels } = await import("./ModelPicker.jsx");
    const out = shortLabels({
      openrouter: [
        { id: "openrouter/deepseek/deepseek-v4.1-flash", label: "deepseek/deepseek-v4.1-flash" },
        { id: "openrouter/acme/twin", label: "acme/twin" },
        { id: "openrouter/zeta/twin", label: "zeta/twin" },
      ],
      "chatgpt-plan": [{ id: "chatgpt-plan/gpt-6.2-sol", label: "gpt-6.2-sol" }],
    });
    expect(out.openrouter.map((r) => r.label)).toEqual(["deepseek-v4.1-flash", "acme/twin", "zeta/twin"]);
    expect(out["chatgpt-plan"][0].label).toBe("gpt-6.2-sol");
    expect(out.openrouter[0].id).toBe("openrouter/deepseek/deepseek-v4.1-flash");
  });
});
