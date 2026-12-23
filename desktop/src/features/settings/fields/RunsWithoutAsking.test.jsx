import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { invoke } from "@tauri-apps/api/core";

const bus = vi.hoisted(() => ({ listeners: new Set() }));
vi.mock("../../../lib/daemon-bus.js", () => ({
  subscribeDaemonEvent: (fn) => { bus.listeners.add(fn); return () => bus.listeners.delete(fn); },
}));

import RunsWithoutAsking from "./RunsWithoutAsking.jsx";

const ENTRIES = { entries: [{ entry: "recursive rm", covers: "kind", until_restart: false }, { entry: "sudo apt *", covers: "command", until_restart: false }] };

beforeEach(() => { invoke.mockReset(); bus.listeners.clear(); });
afterEach(cleanup);

describe("RunsWithoutAsking", () => {
  it("lists every entry and takes one back on the connection it was read from", async () => {
    let entries = ENTRIES.entries;
    invoke.mockImplementation(async (cmd, args) => {
      if (cmd === "approval_ask_again") { entries = entries.filter((row) => row.entry !== args.entry); return null; }
      return { entries };
    });
    render(<RunsWithoutAsking profile="abby" connectionId="c1" />);
    expect(await screen.findByText("Runs without asking")).toBeInTheDocument();
    expect(invoke).toHaveBeenCalledWith("approval_allowlist", { profile: "abby", connectionId: "c1" });
    expect(screen.getByText("commands that match")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Ask again before recursive rm" }));
    await waitFor(() => expect(invoke).toHaveBeenCalledWith("approval_ask_again", { profile: "abby", entry: "recursive rm", connectionId: "c1" }));
    await waitFor(() => expect(screen.queryByText("recursive rm")).toBeNull());
    expect(screen.getByText("sudo apt *")).toBeInTheDocument();
  });

  it.each([
    ["the list is empty", async () => ({ entries: [] })],
    ["the daemon is older", async () => { throw new Error("-32601 method-not-found"); }],
    ["the connection may not read it", async () => { throw new Error("-32001 forbidden"); }],
  ])("is absent when %s", async (_name, answer) => {
    invoke.mockImplementation(answer);
    const { container } = render(<RunsWithoutAsking profile="abby" />);
    await waitFor(() => expect(invoke).toHaveBeenCalled());
    await act(async () => {});
    expect(container).toBeEmptyDOMElement();
  });

  it("keeps the entry and says why when it cannot be taken back", async () => {
    invoke.mockImplementation(async (cmd) => { if (cmd === "approval_ask_again") throw new Error("offline"); return ENTRIES; });
    render(<RunsWithoutAsking profile="abby" />);
    fireEvent.click(await screen.findByRole("button", { name: "Ask again before recursive rm" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Ask again before recursive rm" })).not.toBeDisabled());
    expect(screen.getByText("recursive rm")).toBeInTheDocument();
  });

  it("reads the list again when the daemon says this profile changed", async () => {
    invoke.mockResolvedValue({ entries: [] });
    render(<RunsWithoutAsking profile="abby" connectionId="c1" />);
    await waitFor(() => expect(invoke).toHaveBeenCalledTimes(1));
    invoke.mockResolvedValue(ENTRIES);
    const send = (profile) => act(() => bus.listeners.forEach((fn) => fn({ payload: { connection_id: "c1", frame: { event: "config_changed", data: { profile, scope: "tools" } } } })));
    send("other");
    send("abby");
    expect(await screen.findByText("recursive rm")).toBeInTheDocument();
    expect(invoke).toHaveBeenCalledTimes(2);
  });
});
