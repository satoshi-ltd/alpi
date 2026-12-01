import { beforeEach, describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { invoke } from "@tauri-apps/api/core";

import ChatPane from "./ChatPane.jsx";

globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} };
globalThis.Element.prototype.scrollTo ??= () => {};

beforeEach(() => {
  vi.resetAllMocks();
});

const SUMMARY = { name: "pulse", model: "openrouter/a/x", models: ["openrouter/a/x", "openrouter/a/y"] };
const DETAIL = { model_reasoning_supported: true, model_reasoning_effort: "max", reasoning_efforts: ["low", "medium", "high", "xhigh", "max"] };

describe("ChatPane composer effort", () => {
  it("reads the effort row from the profile detail, which the roster summary lacks", async () => {
    invoke.mockImplementation(async (cmd) => {
      if (cmd === "profile_detail") return DETAIL;
      if (cmd === "resolve_ctx_window") return 128000;
      if (cmd === "ollama_models") return [];
      return null;
    });
    render(
      <ChatPane
        view={{ kind: "profile", profile: "pulse", sessionId: null }}
        profiles={[SUMMARY]}
        activeProfile={SUMMARY}
        sessionData={null}
        onSend={vi.fn()}
        onRewriteMessage={vi.fn()}
        onRetryMessage={vi.fn()}
        canManageProfileSurfaces
      />,
    );
    const trigger = await waitFor(() => {
      const found = screen.getAllByRole("button").find((b) => b.textContent === "x · max");
      expect(found).toBeTruthy();
      return found;
    });
    fireEvent.click(trigger);
    expect(screen.getByRole("radiogroup", { name: "Reasoning effort" }).querySelectorAll('[role="radio"]')).toHaveLength(6);
    expect(screen.getByRole("radio", { name: "Max" })).toHaveAttribute("aria-checked", "true");
    fireEvent.click(screen.getByRole("radio", { name: "Extra high" }));
    await waitFor(() => expect(invoke).toHaveBeenCalledWith("set_config_field", expect.objectContaining({ key: "model_reasoning.effort", value: "xhigh" })));
    await waitFor(() => expect(invoke.mock.calls.filter((c) => c[0] === "profile_detail").length).toBeGreaterThan(1));
  });
});
