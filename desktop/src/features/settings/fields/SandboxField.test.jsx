import { beforeEach, describe, it, expect, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";

const { invoke, notify } = vi.hoisted(() => ({ invoke: vi.fn(async () => null), notify: vi.fn() }));
vi.mock("@tauri-apps/api/core", () => ({ invoke }));
vi.mock("../../../primitives/Notification.jsx", () => ({ useNotify: () => notify }));

import { SandboxField } from "./boundaries.jsx";
import { VoiceField } from "./VoiceField.jsx";

beforeEach(() => { invoke.mockReset().mockResolvedValue(null); notify.mockReset(); });
const sw = (name) => screen.getByRole("switch", { name });

describe("SandboxField", () => {
  it("says the network rule needs the sandbox and offers no dead switch while it is off", () => {
    render(<SandboxField profile={{ name: "doc", sandbox: false, sandbox_allow_network: true }} />);
    expect(screen.getByText("needs the sandbox")).toBeInTheDocument();
    expect(sw("Terminal sandbox")).toHaveAttribute("aria-checked", "false");
    expect(screen.queryByRole("switch", { name: "Sandbox network" })).toBeNull();
  });

  it("sends each switch to its own command", async () => {
    const onSaved = vi.fn();
    render(<SandboxField profile={{ name: "doc", sandbox: true, sandbox_allow_network: false }} onSaved={onSaved} />);
    fireEvent.click(sw("Sandbox network"));
    fireEvent.click(sw("Terminal sandbox"));
    expect(invoke.mock.calls).toEqual([["sandbox_network", { profile: "doc", state: "on" }], ["sandbox_set", { profile: "doc", state: "off" }]]);
    await waitFor(() => expect(onSaved).toHaveBeenCalledTimes(2));
  });

  it("keeps the change when only the refresh after it fails", async () => {
    const onSaved = vi.fn().mockRejectedValue(new Error("offline"));
    render(<SandboxField profile={{ name: "doc", sandbox: false }} onSaved={onSaved} />);
    fireEvent.click(sw("Terminal sandbox"));
    await waitFor(() => expect(sw("Terminal sandbox")).not.toHaveAttribute("aria-busy"));
    expect(onSaved).toHaveBeenCalled();
    expect(sw("Terminal sandbox")).toHaveAttribute("aria-checked", "true");
    expect(notify).not.toHaveBeenCalled();
  });

  it("returns and says so when the daemon refuses", async () => {
    invoke.mockRejectedValue("forbidden");
    render(<SandboxField profile={{ name: "doc", sandbox: true }} />);
    fireEvent.click(sw("Terminal sandbox"));
    expect(sw("Terminal sandbox")).toHaveAttribute("aria-checked", "false");
    await waitFor(() => expect(sw("Terminal sandbox")).toHaveAttribute("aria-checked", "true"));
    expect(notify).toHaveBeenCalledTimes(1);
  });
});

describe("auto-read", () => {
  it("is a switch that returns when the daemon refuses", async () => {
    invoke.mockRejectedValue("offline");
    render(<VoiceField profile={{ name: "doc", voice_auto_read: false }} />);
    fireEvent.click(sw("Auto-read replies"));
    expect(invoke).toHaveBeenCalledWith("voice_set_auto_read", { profile: "doc", enabled: true });
    expect(sw("Auto-read replies")).toHaveAttribute("aria-checked", "true");
    await waitFor(() => expect(sw("Auto-read replies")).toHaveAttribute("aria-checked", "false"));
  });
});
