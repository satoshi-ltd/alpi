import { act, fireEvent, render, screen } from "@testing-library/react";
import { invoke } from "@tauri-apps/api/core";
import { beforeEach, describe, expect, it, vi } from "vitest";

const tail = vi.hoisted(() => ({ live: null, props: null }));
vi.mock("../hooks/useSidecarTail.js", () => ({
  useSidecarTail: (props) => {
    tail.props = props;
    return props.active ? tail.live : null;
  },
}));
vi.mock("../primitives/Notification.jsx", () => ({ useNotify: () => vi.fn() }));

import ChatPane from "./ChatPane.jsx";

globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} };

const profile = { name: "doc", model: "x/y" };
const stub = { at: 0, user: "do a long research", assistant: "", tools: [] };
const pane = (extra = {}) => (
  <ChatPane
    view={{ kind: "profile", profile: "doc", sessionId: "s1" }}
    profiles={[profile]}
    activeProfile={profile}
    connectionId="remote-b"
    sessionData={{ turns: [stub], last_ctx_tokens: 0, in_flight: true }}
    onSend={vi.fn()}
    onCancel={vi.fn()}
    onRewriteMessage={vi.fn()}
    onRetryMessage={vi.fn()}
    {...extra}
  />
);

beforeEach(() => {
  tail.live = null;
  tail.props = null;
  invoke.mockReset();
  invoke.mockImplementation(async () => null);
});

describe("ChatPane — a turn followed after coming back to its chat", () => {
  it("follows the in-flight session and draws its steps and streamed text as a live turn", () => {
    tail.live = { requestId: "rid-1", tools: [], assistant: "Halfway there", note: "", reasoning: "", reasoningDone: true };
    render(pane());
    expect(tail.props).toMatchObject({ profile: "doc", sessionId: "s1", connectionId: "remote-b", active: true });
    expect(screen.getByText("Halfway there")).toBeTruthy();
    expect(screen.getAllByText("do a long research")).toHaveLength(1);
  });

  it("stops the followed turn by its request id, on its own connection, not through the local stream", async () => {
    tail.live = { requestId: "rid-1", tools: [], assistant: "", note: "", reasoning: "" };
    const onCancel = vi.fn();
    render(pane({ onCancel }));
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Stop" })); });
    expect(invoke).toHaveBeenCalledWith("chat_cancel", { profile: "doc", requestId: "rid-1", connectionId: "remote-b" });
    expect(onCancel).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Stopping" })).toBeTruthy();
  });

  it("offers no Stop until the daemon has named the running turn", () => {
    tail.live = { requestId: null, tools: [], assistant: "", note: "", reasoning: "" };
    render(pane());
    expect(screen.queryByRole("button", { name: "Stop" })).toBeNull();
  });

  it("lets Stop be pressed again when the cancel call fails", async () => {
    tail.live = { requestId: "rid-1", tools: [], assistant: "", note: "", reasoning: "" };
    invoke.mockImplementation(async (cmd) => { if (cmd === "chat_cancel") throw new Error("offline"); return null; });
    render(pane());
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Stop" })); });
    expect(screen.getByRole("button", { name: "Stop" })).toBeTruthy();
  });

  it("does not follow while this window streams the turn itself", () => {
    render(pane({ pendingTurn: { requestId: "local-1", profile: "doc", user: stub.user, tools: [], sessionId: "s1" } }));
    expect(tail.props.active).toBe(false);
  });
});
