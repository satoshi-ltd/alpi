import { describe, expect, it, vi } from "vitest";
import { act, render, screen } from "@testing-library/react";

const h = vi.hoisted(() => ({ listeners: [] }));
vi.mock("@tauri-apps/api/core", () => ({ invoke: vi.fn() }));
vi.mock("../primitives/Notification.jsx", () => ({ useNotify: () => () => {} }));
vi.mock("../lib/daemon-bus.js", () => ({ subscribeDaemonEvent: (fn) => {
  h.listeners.push(fn);
  return () => { h.listeners = h.listeners.filter((x) => x !== fn); };
} }));

import { invoke } from "@tauri-apps/api/core";
import MemoryModal from "./MemoryModal.jsx";

globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} };

describe("MemoryModal events", () => {
  it("reloads once for a burst of memory changes", async () => {
    invoke.mockImplementation((cmd) => Promise.resolve(cmd === "profile_memory" ? { "AGENT.md": "hi", "MEMORY.md": "", "USER.md": "" } : null));
    render(<MemoryModal open onClose={vi.fn()} profile="lens" connectionId={null} />);
    await screen.findAllByText(/AGENT/);
    const reads = () => invoke.mock.calls.filter(([cmd]) => cmd === "profile_memory").length;
    const before = reads();
    for (let i = 0; i < 6; i += 1) {
      await act(async () => {
        for (const fn of [...h.listeners]) fn({ payload: { replay: true, frame: { event: "memory_changed", data: { profile: "lens" } } } });
        await new Promise((r) => setTimeout(r, 20));
      });
    }
    await act(async () => { await new Promise((r) => setTimeout(r, 450)); });
    expect(reads()).toBe(before + 1);
  });
});
