import { describe, expect, it, vi } from "vitest";
import { act, render, screen } from "@testing-library/react";

let composerRenders = 0;
vi.mock("../primitives/Composer.jsx", () => ({
  default: () => {
    composerRenders += 1;
    return <div data-testid="composer" />;
  },
}));

import ChatPane from "./ChatPane.jsx";
import { createTurnsStore } from "../lib/turnsStore.js";

globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} };
globalThis.Element.prototype.scrollTo ??= () => {};

describe("ChatPane while an answer streams", () => {
  it("draws the growing answer without drawing the composer again", async () => {
    const profile = { name: "lens", model: "x/y" };
    const profiles = [profile];
    const store = createTurnsStore();
    store.set({ r1: { requestId: "r1", profile: "lens", connectionId: "local", sessionId: "s1", launchSessionId: "s1", at: 1, user: "hola", assistantPreview: "", reasoningPreview: "", tools: [] } });
    const handlers = { onSend: vi.fn(), onCancel: vi.fn(), onRewriteMessage: vi.fn(), onRetryMessage: vi.fn() };
    render(
      <ChatPane
        view={{ kind: "profile", profile: "lens", sessionId: "s1" }}
        profiles={profiles}
        activeProfile={profile}
        connectionId="local"
        sessionData={{ turns: [], last_ctx_tokens: 0 }}
        turnsStore={store}
        {...handlers}
      />,
    );
    await act(async () => { await new Promise((r) => setTimeout(r, 60)); });
    expect(screen.getByTestId("composer")).toBeTruthy();
    const before = composerRenders;
    for (let i = 0; i < 20; i += 1) {
      act(() => store.set((prev) => ({ ...prev, r1: { ...prev.r1, assistantPreview: `${prev.r1.assistantPreview}palabra ` } })));
    }
    await act(async () => { await new Promise((r) => setTimeout(r, 60)); });
    expect(screen.getByText(/palabra palabra/)).toBeTruthy();
    expect(composerRenders).toBe(before);
  });
});
