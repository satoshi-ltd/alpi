import { cleanup, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const dictation = { state: "idle", cancel: vi.fn(), toggle: vi.fn(), available: true, heard: 0 };
vi.mock("@tauri-apps/api/core", () => ({ invoke: vi.fn(async () => []) }));
vi.mock("../primitives/Notification.jsx", () => ({ useNotify: () => vi.fn() }));
vi.mock("./ModelPicker.jsx", () => ({ default: () => null }));
vi.mock("./dictation/useDictation.js", () => ({ NO_SPEECH: Symbol("none"), useDictation: () => dictation }));

import ChatComposer from "./ChatComposer.jsx";
import { clearDraft } from "../lib/drafts.js";

const PROFILE = { name: "scout", pubkey_b64: "pk-scout", model: "a/x", accent: "#3899e2" };

function mount(props = {}) {
  return render(<ChatComposer profiles={[PROFILE]} activeProfile={PROFILE} availableModels={["a/x"]} onSend={vi.fn()} {...props} />);
}

const lit = (container) => container.querySelector("[data-composer-light]");

beforeEach(() => {
  clearDraft("chat|pk-scout");
  dictation.state = "idle";
});

afterEach(cleanup);

describe("ChatComposer light", () => {
  it("is unlit at rest and for a finished or failed turn", () => {
    for (const markState of [null, "idle", "done", "failed"]) {
      const { container, unmount } = mount({ markState });
      expect(lit(container)).toBeNull();
      unmount();
    }
  });

  it("travels while the turn runs, in the profile's colour", () => {
    const { container } = mount({ markState: "working" });
    expect(lit(container).dataset.composerLight).toBe("travel");
    expect(lit(container).style.getPropertyValue("--light-core-light")).toBe("#3590d4");
  });

  it("holds the warning light, no travel, while a question or approval waits", () => {
    const { container } = mount({ markState: "needs" });
    expect(lit(container).dataset.composerLight).toBe("steady");
    expect(lit(container).dataset.warm).toBe("true");
  });

  it("breathes while dictation listens, and not while it only starts or transcribes", () => {
    dictation.state = "listening";
    const { container, unmount } = mount({ markState: "idle" });
    expect(lit(container).dataset.composerLight).toBe("breathe");
    unmount();
    for (const state of ["starting", "transcribing"]) {
      dictation.state = state;
      const view = mount({ markState: "idle" });
      expect(lit(view.container)).toBeNull();
      view.unmount();
    }
  });

  it("holds no warning light for a profile that has no model: that is the profile's setup, not a question", () => {
    const { container } = mount({ activeProfile: { ...PROFILE, model: null }, markState: "needs" });
    expect(lit(container)).toBeNull();
  });

  it("draws no light for a paused profile or a daemon that does not answer", () => {
    const paused = mount({ markState: "working", paused: true });
    expect(lit(paused.container)).toBeNull();
    paused.unmount();
    const offline = mount({ markState: "working", daemonOffline: true });
    expect(lit(offline.container)).toBeNull();
  });
});
