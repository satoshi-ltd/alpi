import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen, fireEvent, act } from "@testing-library/react";

const h = vi.hoisted(() => ({ invoke: vi.fn() }));
vi.mock("@tauri-apps/api/core", () => ({ invoke: h.invoke }));
vi.mock("../../../primitives/Notification.jsx", () => ({ useNotify: () => () => {} }));

import { TierEffortField, TierField } from "./TierField.jsx";

beforeEach(() => {
  h.invoke.mockReset();
  h.invoke.mockResolvedValue([]);
});

const PROFILE = {
  name: "work",
  models: ["openrouter/main", "openrouter/flash"],
  tiers: {
    fast: { model: "openrouter/flash", effort: "low", reasoning_supported: true },
    deep: { model: "", effort: "", reasoning_supported: false },
  },
};

describe("TierField", () => {
  it("picking a model persists tiers.<name>.model via set_config_field", async () => {
    render(<TierField profile={PROFILE} name="deep" onSaved={() => {}} />);
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { expanded: false }));
    });
    await act(async () => {
      fireEvent.click(screen.getByText("main"));
    });
    expect(h.invoke).toHaveBeenCalledWith("set_config_field", {
      profile: "work",
      key: "tiers.deep.model",
      value: "openrouter/main",
      connectionId: null,
    });
  });

  it("configured tier shows only its model, and Profile model in the menu unsets the whole tier", async () => {
    const onSaved = vi.fn();
    render(<TierField profile={PROFILE} name="fast" onSaved={onSaved} />);
    expect(screen.queryByText("Low")).toBeNull();
    expect(screen.queryByText("Clear")).toBeNull();
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { expanded: false, name: /flash/ }));
    });
    const inherit = screen.getByRole("option", { name: /Profile model/ });
    expect(inherit.getAttribute("aria-selected")).toBe("false");
    await act(async () => {
      fireEvent.click(inherit);
    });
    expect(h.invoke).toHaveBeenCalledWith("unset_config_field", {
      profile: "work",
      key: "tiers.fast",
      connectionId: null,
    });
    expect(onSaved).toHaveBeenCalled();
  });

  it("unset tier reads Profile model in its picker and ticks it, naming the model it resolves to", async () => {
    render(<TierField profile={{ ...PROFILE, model: "openrouter/main" }} name="deep" onSaved={() => {}} />);
    expect(screen.queryByText(/main model/)).toBeNull();
    const trigger = screen.getByRole("button", { expanded: false });
    expect(trigger.textContent).toContain("Profile model");
    await act(async () => {
      fireEvent.click(trigger);
    });
    const inherit = screen.getByRole("option", { name: /Profile model/ });
    expect(inherit.getAttribute("aria-selected")).toBe("true");
    expect(inherit.textContent).toContain("main");
  });

  it("a set tier can still go back to Profile model when the profile lists no models", async () => {
    render(<TierField profile={{ ...PROFILE, models: [] }} name="fast" onSaved={() => {}} />);
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { expanded: false, name: /flash/ }));
    });
    await act(async () => {
      fireEvent.click(screen.getByRole("option", { name: /Profile model/ }));
    });
    expect(h.invoke).toHaveBeenCalledWith("unset_config_field", { profile: "work", key: "tiers.fast", connectionId: null });
  });

  it("picking Profile model when already unset writes nothing", async () => {
    render(<TierField profile={PROFILE} name="deep" onSaved={() => {}} />);
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { expanded: false }));
    });
    await act(async () => {
      fireEvent.click(screen.getByRole("option", { name: /Profile model/ }));
    });
    expect(h.invoke).not.toHaveBeenCalledWith("unset_config_field", expect.anything());
    expect(h.invoke).not.toHaveBeenCalledWith("set_config_field", expect.anything());
  });

  it("saves the tier effort on its own field and offers the levels the daemon accepts", async () => {
    render(<TierEffortField profile={{ ...PROFILE, reasoning_efforts: ["low", "medium", "high", "xhigh", "max"] }} name="fast" onSaved={() => {}} />);
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /: Low$/ }));
    });
    expect(screen.getByText("Max")).toBeInTheDocument();
    expect(screen.getByText("Extra high")).toBeInTheDocument();
  });

  it("persists a picked tier effort under tiers.<name>.effort", async () => {
    render(<TierEffortField profile={PROFILE} name="fast" onSaved={() => {}} />);
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /: Low$/ }));
    });
    await act(async () => {
      fireEvent.click(screen.getByText("High"));
    });
    expect(h.invoke).toHaveBeenCalledWith("set_config_field", { profile: "work", key: "tiers.fast.effort", value: "high", connectionId: null });
  });
});
