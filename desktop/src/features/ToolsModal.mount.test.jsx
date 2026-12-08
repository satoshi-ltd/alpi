import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";

globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} };
globalThis.Element.prototype.scrollTo ??= () => {};

const h = vi.hoisted(() => ({ invoke: vi.fn(), listeners: new Set() }));
vi.mock("@tauri-apps/api/core", () => ({ invoke: h.invoke }));
vi.mock("../lib/daemon-bus.js", () => ({ subscribeDaemonEvent: (fn) => { h.listeners.add(fn); return () => h.listeners.delete(fn); } }));
const emit = (profile, connection_id) => h.listeners.forEach((fn) => fn({ payload: { event: "config_changed", data: { profile }, ...(connection_id ? { connection_id } : {}) } }));

import ToolsModal from "./ToolsModal.jsx";

const TOOLS = [
  { name: "edit_file", category: "Filesystem", description: "Targeted edit", tag: 3, parameters: { properties: {}, required: [] } },
  { name: "browser", category: "Web", description: "Headless browser", tag: 0, denied: true, parameters: {} },
];

beforeEach(() => {
  h.invoke.mockReset();
  h.invoke.mockImplementation((cmd, args) =>
    cmd === "profile_tools" && args.connectionId === "c2" ? Promise.resolve(TOOLS) : new Promise(() => {}),
  );
});

describe("ToolsModal (mounted)", () => {
  it("shows a loading state before tools resolve", async () => {
    h.invoke.mockImplementation(() => new Promise(() => {}));
    render(<ToolsModal open onClose={() => {}} profile="muse" connectionId="c2" />);
    expect(screen.getByRole("progressbar", { name: "Loading tools" })).toBeTruthy();
    await waitFor(() => expect(document.querySelectorAll("[role=listbox] li[role=presentation] [class*=listRow]").length).toBeGreaterThan(1));
    await waitFor(() => expect(document.querySelector("[aria-hidden=true][class*=reader]")).not.toBeNull());
    expect(document.body.textContent).not.toMatch(/Loading/);
    expect(screen.queryByText("No tools registered")).toBeNull();
  });

  it("reads each tool's first sentence under its sans name, denied as the meta, and heads the detail with the id to copy", async () => {
    h.invoke.mockImplementation(() => Promise.resolve([
      { ...TOOLS[0], description: "Targeted edit of a file. Use it for small changes." },
      TOOLS[1],
    ]));
    render(<ToolsModal open onClose={() => {}} profile="muse" connectionId="c2" />);
    const options = await screen.findAllByRole("option");
    expect(options[0].querySelector("[class*=rowTitle]").textContent).toBe("edit_file");
    expect(options[0].querySelector("[class*=rowSub]").textContent).toBe("Targeted edit of a file.");
    expect(options[0].querySelector("[class*=rowMeta]")).toBeNull();
    expect(options[1].querySelector("[class*=rowMeta]").textContent).toBe("denied");
    expect(options[1].querySelector("[class*=rowTitle]").className).toMatch(/rowOff/);
    expect(await screen.findByRole("heading", { name: "edit_file" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Copy edit_file" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Copy filesystem/edit_file" })).toBeNull();
    expect(Array.from(document.querySelectorAll("dt")).map((d) => d.textContent)).toEqual(["About", "Category"]);
  });

  it("loads tools pinned to the active connection", async () => {
    render(<ToolsModal open onClose={() => {}} profile="muse" connectionId="c2" />);
    await waitFor(() => expect(h.invoke).toHaveBeenCalledWith("profile_tools", { profile: "muse", connectionId: "c2" }));
    expect((await screen.findAllByText("edit_file")).length).toBeGreaterThan(0);
  });

  it("drops the previous daemon's tools when the connection changes", async () => {
    const Harness = ({ cid }) => (
      <ToolsModal key={`${cid}:muse`} open onClose={() => {}} profile="muse" connectionId={cid} />
    );
    const { rerender } = render(<Harness cid="c2" />);
    expect((await screen.findAllByText("edit_file")).length).toBeGreaterThan(0);
    rerender(<Harness cid="c9" />);
    await waitFor(() => expect(screen.queryByText("edit_file")).toBeNull());
  });
});

describe("ToolsModal switches", () => {
  const SWITCHABLE = [
    { name: "web_fetch", category: "Web", description: "Fetches a URL.", parameters: {}, denied: false, denied_by: [], switchable: true },
    { name: "browser", category: "Web", description: "Headless browser.", parameters: {}, denied: true, denied_by: ["browser"], switchable: true },
    { name: "web_search", category: "Web", description: "Searches.", parameters: {}, denied: true, denied_by: ["web_*"], switchable: false },
    { name: "ask_user", category: "Comms", description: "Asks.", parameters: {}, denied: false, denied_by: [], switchable: true },
  ];

  it("offers Disable on a tool that is on and calls the daemon, then reloads", async () => {
    const { fireEvent } = await import("@testing-library/react");
    let calls = 0;
    h.invoke.mockImplementation((cmd) => {
      if (cmd === "profile_tools") { calls += 1; return Promise.resolve(SWITCHABLE); }
      return Promise.resolve();
    });
    render(<ToolsModal open onClose={() => {}} profile="muse" connectionId="c2" />);
    fireEvent.click(await screen.findByRole("button", { name: /^Disable / }));
    await waitFor(() => expect(h.invoke).toHaveBeenCalledWith("tools_set_denied", { profile: "muse", connectionId: "c2", name: "web_fetch", denied: true }));
    await waitFor(() => expect(calls).toBe(2));
  });

  it("shows off with Enable, denied by a pattern with no action, and asks before a risky change", async () => {
    const { fireEvent } = await import("@testing-library/react");
    h.invoke.mockImplementation((cmd) => (cmd === "profile_tools" ? Promise.resolve(SWITCHABLE) : Promise.resolve()));
    render(<ToolsModal open onClose={() => {}} profile="muse" connectionId="c2" />);
    const options = await screen.findAllByRole("option");
    const meta = (name) => options.find((o) => o.querySelector("[class*=rowTitle]").textContent === name).querySelector("[class*=rowMeta]")?.textContent;
    expect(meta("browser")).toBe("off");
    expect(meta("web_search")).toBe("denied");

    fireEvent.click(options.find((o) => o.textContent.includes("browser")));
    expect(await screen.findByRole("button", { name: /^Enable / })).toBeTruthy();
    fireEvent.click(options.find((o) => o.textContent.includes("web_search")));
    await waitFor(() => expect(screen.queryByRole("button", { name: /Enable|Disable/ })).toBeNull());
    expect(document.body.textContent).toContain("web_*");

    fireEvent.click(options.find((o) => o.textContent.includes("ask_user")));
    fireEvent.click(await screen.findByRole("button", { name: /^Disable / }));
    expect(await screen.findByText("Turn ask_user off for this profile?")).toBeTruthy();
    expect(h.invoke).not.toHaveBeenCalledWith("tools_set_denied", expect.anything());
  });

  it("refetches once for a burst of config_changed of its profile and ignores other profiles", async () => {
    let calls = 0;
    h.invoke.mockImplementation((cmd) => {
      if (cmd === "profile_tools") { calls += 1; return Promise.resolve(SWITCHABLE); }
      return Promise.resolve();
    });
    render(<ToolsModal open onClose={() => {}} profile="muse" connectionId="c2" />);
    expect((await screen.findAllByRole("option")).length).toBe(4);
    emit("other");
    emit("muse", "c9");
    emit("muse", "c2");
    emit("muse");
    emit("muse");
    await waitFor(() => expect(calls).toBe(2));
    await new Promise((r) => setTimeout(r, 400));
    expect(calls).toBe(2);
  });

  it("holds the button while a switch is in flight", async () => {
    const { fireEvent } = await import("@testing-library/react");
    let release = null;
    h.invoke.mockImplementation((cmd) => {
      if (cmd === "profile_tools") return Promise.resolve(SWITCHABLE);
      if (cmd === "tools_set_denied") return new Promise((r) => { release = r; });
      return Promise.resolve();
    });
    render(<ToolsModal open onClose={() => {}} profile="muse" connectionId="c2" />);
    const button = await screen.findByRole("button", { name: /^Disable / });
    fireEvent.click(button);
    await waitFor(() => expect(button.disabled).toBe(true));
    fireEvent.click(button);
    expect(h.invoke.mock.calls.filter(([c]) => c === "tools_set_denied").length).toBe(1);
    release({ ok: true });
    await waitFor(() => expect(screen.getByRole("button", { name: /^Disable / }).disabled).toBe(false));
  });

  it("keeps the list when the switch and the refetch after it fail", async () => {
    const { fireEvent } = await import("@testing-library/react");
    let calls = 0;
    h.invoke.mockImplementation((cmd) => {
      if (cmd === "profile_tools") { calls += 1; return calls === 1 ? Promise.resolve(SWITCHABLE) : Promise.reject(new Error("offline")); }
      if (cmd === "tools_set_denied") return Promise.reject(new Error("forbidden"));
      return Promise.resolve();
    });
    render(<ToolsModal open onClose={() => {}} profile="muse" connectionId="c2" />);
    fireEvent.click(await screen.findByRole("button", { name: /^Disable / }));
    await waitFor(() => expect(calls).toBe(2));
    expect((await screen.findAllByRole("option")).length).toBe(4);
    expect(screen.getByRole("heading", { name: "web_fetch" })).toBeTruthy();
    expect(screen.getByRole("button", { name: /^Disable / }).disabled).toBe(false);
  });

  it("offers no switch to a daemon that does not send switchable", async () => {
    render(<ToolsModal open onClose={() => {}} profile="muse" connectionId="c2" />);
    expect(await screen.findByRole("heading", { name: "edit_file" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Enable|Disable/ })).toBeNull();
  });
});
