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
