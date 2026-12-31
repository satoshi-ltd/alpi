import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";

const invoke = vi.fn(async () => []);
const notify = vi.fn();
vi.mock("@tauri-apps/api/core", () => ({ invoke: (...args) => invoke(...args) }));
vi.mock("../primitives/Notification.jsx", () => ({ useNotify: () => notify }));

import ChatComposer from "./ChatComposer.jsx";
import { clearDraft } from "../lib/drafts.js";

const PROFILE = {
  name: "scout",
  pubkey_b64: "pk-scout",
  model: "a/x",
  model_reasoning_supported: true,
  model_reasoning_effort: "medium",
};

function mount(props = {}) {
  return render(
    <ChatComposer
      profiles={[PROFILE]}
      activeProfile={PROFILE}
      availableModels={["a/x", "a/y"]}
      onSend={vi.fn()}
      {...props}
    />,
  );
}

beforeEach(() => {
  clearDraft("chat|pk-scout");
  invoke.mockReset();
  invoke.mockImplementation(async () => []);
  notify.mockReset();
});

describe("ChatComposer paused and offline", () => {
  it("shows no status row and no Resume while paused, even after typing", () => {
    mount({ activeProfile: { ...PROFILE, paused: true }, paused: true });
    expect(screen.getByPlaceholderText("Paused — resume to chat")).toBeDisabled();
    fireEvent.change(screen.getByPlaceholderText("Paused — resume to chat"), { target: { value: "x" } });
    expect(screen.queryByRole("status")).toBeNull();
    expect(screen.queryByRole("button", { name: "Resume" })).toBeNull();
  });

  it("says why sending is paused when the daemon is offline, with no Resume", () => {
    mount({ daemonOffline: true });
    expect(screen.getByRole("status")).toHaveTextContent("Daemon offline — sending paused");
    expect(screen.queryByRole("button", { name: "Resume" })).toBeNull();
    expect(screen.getByPlaceholderText("Message scout…")).toBeInTheDocument();
  });

  it("shows no reason when the composer is usable", () => {
    mount();
    expect(screen.queryByRole("status")).toBeNull();
  });
});

describe("ChatComposer model and effort", () => {
  it("names only the model on the trigger; the effort shows in the open menu", () => {
    mount();
    const trigger = screen.getByRole("button", { name: /x/ });
    expect(trigger).toHaveTextContent("x");
    expect(trigger).not.toHaveTextContent("medium");
  });

  it("applies an effort pick through the same config field settings use, without a Save", async () => {
    mount({ connectionId: "c1" });
    fireEvent.click(screen.getByText("x").closest("button"));
    fireEvent.keyDown(screen.getByRole("slider"), { key: "ArrowRight" });
    expect(invoke).toHaveBeenCalledWith("set_config_field", {
      profile: "scout",
      key: "model_reasoning.effort",
      value: "high",
      connectionId: "c1",
    });
    expect(screen.getByRole("slider")).toHaveAttribute("aria-valuetext", "High");
  });

  it("refreshes the profiles after a saved effort so a remount shows it", async () => {
    const onProfileSaved = vi.fn();
    const view = mount({ onProfileSaved });
    fireEvent.click(screen.getByText("x").closest("button"));
    fireEvent.keyDown(screen.getByRole("slider"), { key: "ArrowRight" });
    await waitFor(() => expect(onProfileSaved).toHaveBeenCalledTimes(1));
    view.unmount();
    mount({ activeProfile: { ...PROFILE, model_reasoning_effort: "high" } });
    fireEvent.click(screen.getByText("x").closest("button"));
    expect(screen.getByRole("slider")).toHaveAttribute("aria-valuetext", "High");
  });

  it("does not refresh when the save fails", async () => {
    invoke.mockImplementation(async (cmd) => {
      if (cmd === "set_config_field") throw new Error("nope");
      return [];
    });
    const onProfileSaved = vi.fn();
    mount({ onProfileSaved });
    fireEvent.click(screen.getByText("x").closest("button"));
    fireEvent.keyDown(screen.getByRole("slider"), { key: "ArrowLeft" });
    await waitFor(() => expect(notify).toHaveBeenCalled());
    expect(onProfileSaved).not.toHaveBeenCalled();
  });

  it("reverts and reports when the daemon refuses the effort", async () => {
    invoke.mockImplementation(async (cmd) => {
      if (cmd === "set_config_field") throw new Error("nope");
      return [];
    });
    mount();
    fireEvent.click(screen.getByText("x").closest("button"));
    fireEvent.keyDown(screen.getByRole("slider"), { key: "ArrowLeft" });
    await waitFor(() => expect(notify).toHaveBeenCalledWith(expect.objectContaining({ kind: "danger" })));
    expect(screen.getByRole("slider")).toHaveAttribute("aria-valuetext", "Medium");
  });

  it("hides the effort row for a model without reasoning", () => {
    mount({ activeProfile: { ...PROFILE, model_reasoning_supported: false } });
    fireEvent.click(screen.getByRole("button", { name: /x/ }));
    expect(screen.queryByRole("slider")).toBeNull();
  });
});

describe("ChatComposer model picker by role", () => {
  it("admin: the picker is in the composer", () => {
    mount();
    expect(document.querySelector("button[aria-expanded]")).not.toBeNull();
  });

  it("member: no model or reasoning picker, even with several models to choose from", () => {
    mount({ canManageProfileSurfaces: false });
    expect(document.querySelector("button[aria-expanded]")).toBeNull();
    expect(screen.queryByRole("slider", { name: "Reasoning effort" })).toBeNull();
  });
});

describe("ChatComposer dictation errors", () => {
  it("says the microphone is off and where to allow it", async () => {
    globalThis.AudioContext = class { close() {} };
    globalThis.AudioWorkletNode = class {};
    globalThis.navigator.mediaDevices = { getUserMedia: vi.fn(async () => { throw Object.assign(new Error("not allowed by the user agent"), { name: "NotAllowedError" }); }) };
    invoke.mockImplementation(async () => []);
    try {
      mount();
      fireEvent.click(await screen.findByRole("button", { name: "Dictate" }));
      await waitFor(() => expect(notify).toHaveBeenCalledWith({ title: "Microphone access is off for Alpi", hint: "Allow it in your system’s privacy settings", kind: "danger" }));
    } finally {
      delete globalThis.AudioContext;
      delete globalThis.AudioWorkletNode;
      delete globalThis.navigator.mediaDevices;
    }
  });

  it("says the engine failed instead of leaving the composer listening", async () => {
    globalThis.AudioContext = class { audioWorklet = { addModule: async () => {} }; close() {} };
    globalThis.AudioWorkletNode = class {};
    globalThis.navigator.mediaDevices = { getUserMedia: vi.fn(async () => ({ getTracks: () => [{ stop() {} }] })) };
    invoke.mockImplementation(async (cmd) => {
      if (cmd === "dictation_start") throw "cannot load the speech model: truncated";
      return [];
    });
    try {
      mount();
      fireEvent.click(await screen.findByRole("button", { name: "Dictate" }));
      await waitFor(() => expect(notify).toHaveBeenCalled());
      const toast = JSON.stringify(notify.mock.calls.at(-1)[0]);
      expect(toast).toMatch(/Couldn’t transcribe/);
      expect(toast).toMatch(/cannot load the speech model/);
      expect(screen.getByRole("button", { name: "Dictate" })).toBeTruthy();
    } finally {
      delete globalThis.AudioContext;
      delete globalThis.AudioWorkletNode;
      delete globalThis.navigator.mediaDevices;
    }
  });
});
