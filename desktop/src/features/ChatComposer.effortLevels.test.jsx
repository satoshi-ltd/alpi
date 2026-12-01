import { describe, it, expect, vi } from "vitest";
import { render } from "@testing-library/react";

const seen = vi.hoisted(() => ({ props: null }));
vi.mock("@tauri-apps/api/core", () => ({ invoke: vi.fn(async () => []) }));
vi.mock("./ModelPicker.jsx", () => ({ default: (props) => { seen.props = props; return null; } }));

import ChatComposer from "./ChatComposer.jsx";

describe("ChatComposer effort levels", () => {
  it("hands the model picker the levels the daemon accepts, or the legacy three", () => {
    const profile = { name: "pulse", model: "a/x", model_reasoning_supported: true, model_reasoning_effort: "max" };
    const view = render(<ChatComposer profiles={[profile]} activeProfile={{ ...profile, reasoning_efforts: ["low", "medium", "high", "xhigh", "max"] }} onSend={vi.fn()} />);
    expect(seen.props.effortLevels).toEqual(["low", "medium", "high", "xhigh", "max"]);
    view.rerender(<ChatComposer profiles={[profile]} activeProfile={profile} onSend={vi.fn()} />);
    expect(seen.props.effortLevels).toEqual(["low", "medium", "high"]);
  });
});
