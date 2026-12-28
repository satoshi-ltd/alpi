import { describe, it, expect, beforeEach, vi } from "vitest";
import { renderHook, act, waitFor } from "@testing-library/react";

let mockCall;
let mockCallStream;
let lastStreamHandlers;
let lastStreamHandle;

vi.mock("../lib/EndpointContext", () => ({
  useEndpoint: () => ({
    call: mockCall,
    callStream: mockCallStream,
  }),
}));

// rAF in jsdom: run synchronously so deltas flush in-test.
beforeEach(() => {
  lastStreamHandlers = null;
  lastStreamHandle = { cancel: vi.fn() };
  mockCall = vi.fn(async () => ({ events: [] }));
  mockCallStream = vi.fn((method, params, handlers) => {
    lastStreamHandlers = handlers;
    return lastStreamHandle;
  });
  if (typeof globalThis.requestAnimationFrame !== "function") {
    globalThis.requestAnimationFrame = (cb) => setTimeout(cb, 0);
    globalThis.cancelAnimationFrame = (id) => clearTimeout(id);
  }
});

// Import AFTER vi.mock so the hook gets the mocked useEndpoint.
const { useChatSend } = await import("./useChatSend.js");

describe("useChatSend.send", () => {
  it("does nothing without text or profile", () => {
    const { result } = renderHook(() => useChatSend({ profile: "doc" }));
    act(() => result.current.send(""));
    expect(mockCallStream).not.toHaveBeenCalled();
  });

  it("starts a stream and exposes pendingTurn", () => {
    const { result } = renderHook(() => useChatSend({ profile: "doc" }));
    act(() => result.current.send("hello"));
    expect(mockCallStream).toHaveBeenCalledTimes(1);
    const [method, params] = mockCallStream.mock.calls[0];
    expect(method).toBe("host.chat.send");
    expect(params.profile).toBe("doc");
    expect(params.text).toBe("hello");
    expect(typeof params.request_id).toBe("string");
    expect(result.current.pendingTurn.user).toBe("hello");
    expect(result.current.pendingTurn.pending).toBe(true);
  });

  it("forwards rewrite_from_turn when options.rewriteFromTurn is an integer", () => {
    const { result } = renderHook(() => useChatSend({ profile: "doc", sessionId: "s-1" }));
    act(() => result.current.send("edited text", { rewriteFromTurn: 4 }));
    const [, params] = mockCallStream.mock.calls[0];
    expect(params.rewrite_from_turn).toBe(4);
    expect(params.session_id).toBe("s-1");
  });

  it("omits rewrite_from_turn for normal sends", () => {
    const { result } = renderHook(() => useChatSend({ profile: "doc" }));
    act(() => result.current.send("hello"));
    const [, params] = mockCallStream.mock.calls[0];
    expect(params).not.toHaveProperty("rewrite_from_turn");
  });

  it("ignores rewriteFromTurn when it is not an integer", () => {
    const { result } = renderHook(() => useChatSend({ profile: "doc" }));
    act(() => result.current.send("hello", { rewriteFromTurn: "3" }));
    const [, params] = mockCallStream.mock.calls[0];
    expect(params).not.toHaveProperty("rewrite_from_turn");
  });

  it("session_start frame pins sessionId on pendingTurn", () => {
    const { result } = renderHook(() => useChatSend({ profile: "doc" }));
    act(() => result.current.send("hi"));
    act(() => lastStreamHandlers.onFrame({ event: "session_start", session_id: "sess-1" }));
    expect(result.current.pendingTurn.sessionId).toBe("sess-1");
  });

  it("tool_start adds a tool entry; tool_end marks ok", () => {
    const { result } = renderHook(() => useChatSend({ profile: "doc" }));
    act(() => result.current.send("hi"));
    act(() => lastStreamHandlers.onFrame({ event: "session_start", session_id: "sess-1" }));
    act(() =>
      lastStreamHandlers.onFrame({
        event: "tool_start", tool_id: "t1", name: "search", args: { q: "x" },
      }),
    );
    expect(result.current.pendingTurn.tools).toHaveLength(1);
    expect(result.current.pendingTurn.tools[0]).toMatchObject({ tool_id: "t1", name: "search", ok: null });
    act(() =>
      lastStreamHandlers.onFrame({ event: "tool_end", tool_id: "t1", ok: true, output: "ok" }),
    );
    expect(result.current.pendingTurn.tools[0]).toMatchObject({ tool_id: "t1", ok: true, output: "ok" });
  });

  it("text followed by a tool call becomes the work's current step, then that tool's segment, never the answer", async () => {
    const { result } = renderHook(() => useChatSend({ profile: "doc" }));
    act(() => result.current.send("hi"));
    act(() => lastStreamHandlers.onFrame({ event: "session_start", session_id: "sess-1" }));
    act(() => lastStreamHandlers.onFrame({ event: "assistant_delta", text: "Sweeping Bitbucket now" }));
    act(() => lastStreamHandlers.onFrame({ event: "tool_calls_pending" }));
    await waitFor(() => expect(result.current.pendingTurn.note).toBe("Sweeping Bitbucket now"));
    expect(result.current.pendingTurn.assistant).toBe("");
    act(() => lastStreamHandlers.onFrame({ event: "tool_start", tool_id: "t1", name: "search", args: {} }));
    expect(result.current.pendingTurn.note).toBe("");
    expect(result.current.pendingTurn.tools[0].reasoning).toContain("Sweeping Bitbucket now");
    act(() => lastStreamHandlers.onFrame({ event: "tool_end", tool_id: "t1", ok: true, output: "ok" }));
    act(() => lastStreamHandlers.onFrame({ event: "assistant_delta", text: "78 force reviews" }));
    await waitFor(() => expect(result.current.pendingTurn.assistant).toBe("78 force reviews"));
  });

  it("a turn with no tool call keeps its text as the answer", async () => {
    const { result } = renderHook(() => useChatSend({ profile: "doc" }));
    act(() => result.current.send("hi"));
    act(() => lastStreamHandlers.onFrame({ event: "assistant_delta", text: "Hello" }));
    await waitFor(() => expect(result.current.pendingTurn.assistant).toBe("Hello"));
    expect(result.current.pendingTurn.note ?? "").toBe("");
  });

  it("onDone calls onCompleted({ok:true}) and clears pendingTurn", async () => {
    const onCompleted = vi.fn();
    const { result } = renderHook(() => useChatSend({ profile: "doc", onCompleted }));
    act(() => result.current.send("hi"));
    act(() => lastStreamHandlers.onFrame({ event: "session_start", session_id: "sess-1" }));
    await act(async () => {
      await lastStreamHandlers.onDone();
    });
    expect(onCompleted).toHaveBeenCalledWith(
      expect.objectContaining({ ok: true, sessionId: "sess-1" }),
    );
    expect(result.current.pendingTurn).toBeNull();
  });

  it("onDone hands onCompleted the turn's user text so the caller can find the persisted turn", async () => {
    const onCompleted = vi.fn();
    const { result } = renderHook(() => useChatSend({ profile: "doc", onCompleted }));
    act(() => result.current.send("  hola  "));
    act(() => lastStreamHandlers.onFrame({ event: "session_start", session_id: "sess-1" }));
    await act(async () => {
      await lastStreamHandlers.onDone();
    });
    expect(onCompleted).toHaveBeenCalledWith(
      expect.objectContaining({ ok: true, sessionId: "sess-1", userText: "hola" }),
    );
  });

  it("the finished turn holds its slot while onCompleted runs, then settles", async () => {
    let release;
    const onCompleted = vi.fn(() => new Promise((r) => { release = r; }));
    const { result } = renderHook(() => useChatSend({ profile: "doc", onCompleted }));
    act(() => result.current.send("hola"));
    act(() => lastStreamHandlers.onFrame({ event: "reply", text: "the answer" }));
    let done;
    act(() => { done = lastStreamHandlers.onDone(); });
    expect(result.current.pendingTurn.assistant).toBe("the answer");
    expect(result.current.pendingTurn.pending).toBe(false);
    expect(result.current.isStreaming).toBe(false);
    await act(async () => {
      release(true);
      await done;
    });
    expect(result.current.pendingTurn).toBeNull();
  });

  it("settles the finished turn even when the confirming read cannot prove it landed", async () => {
    const onCompleted = vi.fn(async () => false);
    const { result } = renderHook(() => useChatSend({ profile: "doc", onCompleted }));
    act(() => result.current.send("hola"));
    act(() => lastStreamHandlers.onFrame({ event: "session_start", session_id: "sess-1" }));
    act(() => lastStreamHandlers.onFrame({ event: "reply", text: "the answer" }));
    await act(async () => {
      await lastStreamHandlers.onDone();
    });
    expect(result.current.pendingTurn).toBeNull();
    expect(result.current.isStreaming).toBe(false);
  });

  it("settles the finished turn when onCompleted throws", async () => {
    const onCompleted = vi.fn(async () => { throw new Error("offline"); });
    const { result } = renderHook(() => useChatSend({ profile: "doc", onCompleted }));
    act(() => result.current.send("hola"));
    act(() => lastStreamHandlers.onFrame({ event: "reply", text: "the answer" }));
    await act(async () => {
      await lastStreamHandlers.onDone();
    });
    expect(result.current.pendingTurn).toBeNull();
  });

  it("hands onCompleted the frontier the turn was sent against", async () => {
    const onCompleted = vi.fn(async () => true);
    const { result } = renderHook(() => useChatSend({ profile: "doc", onCompleted }));
    act(() => result.current.send("hola", { baseline: { count: 4, endedAt: 99 } }));
    expect(result.current.pendingTurn.baseline).toEqual({ count: 4, endedAt: 99 });
    await act(async () => {
      await lastStreamHandlers.onDone();
    });
    expect(onCompleted).toHaveBeenCalledWith(
      expect.objectContaining({ ok: true, baseline: { count: 4, endedAt: 99 } }),
    );
    expect(result.current.pendingTurn).toBeNull();
  });

  it("isSending flips synchronously inside send, before any re-render", () => {
    const { result } = renderHook(() => useChatSend({ profile: "doc" }));
    expect(result.current.isSending()).toBe(false);
    act(() => {
      result.current.send("hola");
      expect(result.current.isSending()).toBe(true);
      expect(result.current.isStreaming).toBe(false);
    });
    expect(result.current.isSending()).toBe(true);
    expect(result.current.isStreaming).toBe(true);
  });

  it("isSending goes false the moment the turn stops streaming", async () => {
    const onCompleted = vi.fn(async () => true);
    const { result } = renderHook(() => useChatSend({ profile: "doc", onCompleted }));
    act(() => result.current.send("hola"));
    await act(async () => {
      await lastStreamHandlers.onDone();
    });
    expect(result.current.isSending()).toBe(false);
  });

  it("a late delta flush lands on the turn that owns the slot instead of being swallowed", async () => {
    mockCall.mockResolvedValueOnce({
      events: [
        { frame: { event: "session_start", session_id: "sess-1" } },
        { frame: { event: "assistant_delta", text: "recovered" } },
        { frame: { event: "reply", text: "the answer", session_id: "sess-1" } },
        { frame: { event: "done", session_id: "sess-1" } },
      ],
    });
    const onCompleted = vi.fn(async () => true);
    const { result } = renderHook(() => useChatSend({ profile: "doc", onCompleted }));
    act(() => result.current.send("hola"));
    act(() => lastStreamHandlers.onFrame({ event: "session_start", session_id: "sess-1" }));
    await act(async () => {
      await lastStreamHandlers.onError(new Error("ws died"));
    });
    expect(result.current.pendingTurn).toBeNull();

    act(() => result.current.send("otra"));
    act(() => lastStreamHandlers.onFrame({ event: "assistant_delta", text: "second answer" }));
    await act(async () => { await new Promise((r) => setTimeout(r, 50)); });
    expect(result.current.pendingTurn.user).toBe("otra");
    expect(result.current.pendingTurn.assistant).toBe("second answer");
  });

  it("never lets a streaming reply grow past its cap", async () => {
    const { MAX_STREAMED_CHARS } = await import("./useChatSend.js");
    const { result } = renderHook(() => useChatSend({ profile: "doc" }));
    act(() => result.current.send("hola"));
    act(() => lastStreamHandlers.onFrame({ event: "session_start", session_id: "sess-1" }));
    const chunk = "x".repeat(Math.ceil(MAX_STREAMED_CHARS / 3));
    for (let i = 0; i < 5; i++) {
      act(() => lastStreamHandlers.onFrame({ event: "assistant_delta", text: chunk }));
      act(() => lastStreamHandlers.onFrame({ event: "reasoning_delta", text: chunk }));
      await act(async () => { await new Promise((r) => setTimeout(r, 5)); });
    }
    expect(result.current.pendingTurn.assistant.length).toBe(MAX_STREAMED_CHARS);
    expect(result.current.pendingTurn.reasoning.length).toBeLessThanOrEqual(MAX_STREAMED_CHARS);
  });

  it("caps every tool field a daemon streams into one turn", async () => {
    const { MAX_TOOL_FIELD_CHARS, MAX_TURN_TOOLS } = await import("./useChatSend.js");
    const { result } = renderHook(() => useChatSend({ profile: "doc" }));
    act(() => result.current.send("hola"));
    const huge = "y".repeat(MAX_TOOL_FIELD_CHARS * 3);
    act(() => lastStreamHandlers.onFrame({ event: "tool_start", tool_id: "t0", name: "read_file", args: { path: huge } }));
    act(() => lastStreamHandlers.onFrame({ event: "tool_state", tool_id: "t0", text: huge }));
    act(() => lastStreamHandlers.onFrame({ event: "tool_end", tool_id: "t0", ok: true, output: huge }));
    const tool = result.current.pendingTurn.tools[0];
    expect(tool.output.length).toBe(MAX_TOOL_FIELD_CHARS);
    expect(tool.text.length).toBe(MAX_TOOL_FIELD_CHARS);
    expect(tool.args).toEqual({ truncated: true });
    act(() => {
      for (let i = 1; i <= MAX_TURN_TOOLS + 50; i++) lastStreamHandlers.onFrame({ event: "tool_start", tool_id: `t${i}`, name: "x" });
    });
    expect(result.current.pendingTurn.tools.length).toBe(MAX_TURN_TOOLS);
  });

  it("a throttled stream close shows the rate-limit notice on the turn and never resends it", async () => {
    const { RpcError, RATE_LIMITED, RATE_LIMITED_MESSAGE } = await import("../lib/rpc.js");
    const { result } = renderHook(() => useChatSend({ profile: "doc" }));
    act(() => result.current.send("hola"));
    await act(async () => {
      await lastStreamHandlers.onError(new RpcError(RATE_LIMITED, RATE_LIMITED_MESSAGE, { close_code: 1013, reason: "auth-rate-limited" }));
    });
    expect(result.current.pendingTurn.error).toBe(RATE_LIMITED_MESSAGE);
    expect(result.current.pendingTurn.pending).toBe(false);
    await act(async () => { await new Promise((r) => setTimeout(r, 30)); });
    expect(mockCallStream).toHaveBeenCalledTimes(1);
  });

  it("cancel cancels the stream handle and clears pendingTurn", async () => {
    const { result } = renderHook(() => useChatSend({ profile: "doc" }));
    act(() => result.current.send("hi"));
    await act(async () => { result.current.cancel(); });
    expect(lastStreamHandle.cancel).toHaveBeenCalled();
    expect(result.current.pendingTurn).toBeNull();
  });

  it("cancel keeps the partial turn on screen until the read it triggers settles", async () => {
    let release;
    const onCompleted = vi.fn(() => new Promise((r) => { release = r; }));
    const { result } = renderHook(() => useChatSend({ profile: "doc", onCompleted }));
    act(() => result.current.send("hola"));
    act(() => lastStreamHandlers.onFrame({ event: "reply", text: "partial answer" }));
    await act(async () => { result.current.cancel(); });
    expect(result.current.pendingTurn.assistant).toBe("partial answer");
    expect(result.current.pendingTurn.pending).toBe(false);
    expect(result.current.pendingTurn.cancelled).toBe(true);
    await act(async () => { release(false); });
    expect(result.current.pendingTurn).toBeNull();
  });

  it("a second cancel while the first is still settling does not wipe the partial", async () => {
    let release;
    const onCompleted = vi.fn(() => new Promise((r) => { release = r; }));
    const { result } = renderHook(() => useChatSend({ profile: "doc", onCompleted }));
    act(() => result.current.send("hola"));
    act(() => lastStreamHandlers.onFrame({ event: "reply", text: "partial answer" }));
    await act(async () => { result.current.cancel(); });
    await act(async () => { result.current.cancel(); });
    expect(result.current.pendingTurn).not.toBeNull();
    expect(result.current.pendingTurn.assistant).toBe("partial answer");
    await act(async () => { release(true); });
    expect(result.current.pendingTurn).toBeNull();
  });

  it("cancel settles the partial turn even when the read it triggers fails", async () => {
    const onCompleted = vi.fn(async () => { throw new Error("offline"); });
    const { result } = renderHook(() => useChatSend({ profile: "doc", onCompleted }));
    act(() => result.current.send("hola"));
    act(() => lastStreamHandlers.onFrame({ event: "reply", text: "partial answer" }));
    await act(async () => { result.current.cancel(); });
    expect(result.current.pendingTurn).toBeNull();
  });

  it("cancel reports the abandoned turn so the caller can pull the interrupted turn the daemon kept", () => {
    const onCompleted = vi.fn();
    const { result } = renderHook(() => useChatSend({ profile: "doc", onCompleted }));
    act(() => result.current.send("hi", { baseline: { count: 2, endedAt: 7 } }));
    act(() => lastStreamHandlers.onFrame({ event: "session_start", session_id: "sess-9" }));
    act(() => result.current.cancel());
    expect(onCompleted).toHaveBeenCalledWith({
      ok: false,
      cancelled: true,
      sessionId: "sess-9",
      userText: "hi",
      baseline: { count: 2, endedAt: 7 },
    });
  });

  it("cancel with nothing in flight reports nothing", async () => {
    const onCompleted = vi.fn(async () => true);
    const { result } = renderHook(() => useChatSend({ profile: "doc", onCompleted }));
    act(() => result.current.send("hi"));
    await act(async () => {
      await lastStreamHandlers.onDone();
    });
    onCompleted.mockClear();
    act(() => result.current.cancel());
    expect(onCompleted).not.toHaveBeenCalled();
  });

  it("onError reports the minted session id so a dead stream does not orphan the new thread", async () => {
    mockCall.mockResolvedValueOnce({ events: [] });
    const onCompleted = vi.fn();
    const { result } = renderHook(() => useChatSend({ profile: "doc", onCompleted }));
    act(() => result.current.send("hi", { baseline: { count: 0, endedAt: 0 } }));
    act(() => lastStreamHandlers.onFrame({ event: "session_start", session_id: "sess-9" }));
    await act(async () => {
      await lastStreamHandlers.onError(new Error("ws died"));
    });
    expect(onCompleted).toHaveBeenCalledWith(
      expect.objectContaining({
        ok: false,
        sessionId: "sess-9",
        userText: "hi",
        baseline: { count: 0, endedAt: 0 },
      }),
    );
  });

  it("unmount detaches but does NOT cancel — daemon work survives screen exit", () => {
    lastStreamHandle = { cancel: vi.fn(), detach: vi.fn() };
    const { result, unmount } = renderHook(() => useChatSend({ profile: "doc" }));
    act(() => result.current.send("research awake"));
    unmount();
    expect(lastStreamHandle.detach).toHaveBeenCalledTimes(1);
    expect(lastStreamHandle.cancel).not.toHaveBeenCalled();
  });

  it("onError recovers from sidecar when host.chat.events_since contains done", async () => {
    mockCall.mockResolvedValueOnce({
      events: [
        { frame: { event: "session_start", session_id: "sess-1" } },
        { frame: { event: "assistant_delta", text: "Hello" } },
        { frame: { event: "reply", text: "Hello world", session_id: "sess-1" } },
        { frame: { event: "done", session_id: "sess-1" } },
      ],
    });
    const onCompleted = vi.fn();
    const { result } = renderHook(() => useChatSend({ profile: "doc", onCompleted }));
    act(() => result.current.send("hi"));
    act(() => lastStreamHandlers.onFrame({ event: "session_start", session_id: "sess-1" }));
    await act(async () => {
      await lastStreamHandlers.onError(new Error("ws died"));
    });
    expect(mockCall).toHaveBeenCalledWith(
      "host.chat.events_since",
      expect.objectContaining({ profile: "doc", session_id: "sess-1" }),
    );
    expect(onCompleted).toHaveBeenCalledWith(
      expect.objectContaining({ ok: true, recovered: true, sessionId: "sess-1" }),
    );
    expect(result.current.pendingTurn).toBeNull();
  });

  it("recovers a long turn page by page instead of stopping at the first thousand frames", async () => {
    const first = Array.from({ length: 1000 }, (_, i) => ({ seq: i + 1, frame: { event: "assistant_delta", text: "x" } }));
    mockCall
      .mockResolvedValueOnce({ events: first })
      .mockResolvedValueOnce({ events: [
        { seq: 1001, frame: { event: "reply", text: "whole answer", session_id: "sess-1" } },
        { seq: 1002, frame: { event: "done", session_id: "sess-1" } },
      ] });
    const onCompleted = vi.fn();
    const { result } = renderHook(() => useChatSend({ profile: "doc", onCompleted }));
    act(() => result.current.send("hi"));
    act(() => lastStreamHandlers.onFrame({ event: "session_start", session_id: "sess-1" }));
    await act(async () => {
      await lastStreamHandlers.onError(new Error("ws died"));
    });
    expect(mockCall.mock.calls.map(([, params]) => params.after_seq)).toEqual([0, 1000]);
    expect(onCompleted).toHaveBeenCalledWith(expect.objectContaining({ ok: true, recovered: true }));
  });

  it("onError surfaces the partial preview + error when sidecar has no done", async () => {
    mockCall.mockResolvedValueOnce({
      events: [
        { frame: { event: "session_start", session_id: "sess-1" } },
        { frame: { event: "assistant_delta", text: "Hel" } },
      ],
    });
    const onCompleted = vi.fn();
    const { result } = renderHook(() => useChatSend({ profile: "doc", onCompleted }));
    act(() => result.current.send("hi"));
    act(() => lastStreamHandlers.onFrame({ event: "session_start", session_id: "sess-1" }));
    await act(async () => {
      await lastStreamHandlers.onError(new Error("ws died"));
    });
    expect(onCompleted).toHaveBeenCalledWith(
      expect.objectContaining({ ok: false }),
    );
    expect(result.current.pendingTurn.error).toMatch(/ws died/);
    expect(result.current.pendingTurn.pending).toBe(false);
  });

  it("onError leaves preview untouched when sidecar returns empty (defensive)", async () => {
    mockCall.mockResolvedValueOnce({ events: [] });
    const { result } = renderHook(() => useChatSend({ profile: "doc" }));
    act(() => result.current.send("hi"));
    act(() => lastStreamHandlers.onFrame({ event: "session_start", session_id: "sess-1" }));
    // `reply` sets assistant synchronously (assistant_delta goes through rAF, which jsdom doesn't tick reliably).
    act(() => lastStreamHandlers.onFrame({ event: "reply", text: "partial reply" }));
    expect(result.current.pendingTurn.assistant).toBe("partial reply");
    await act(async () => {
      await lastStreamHandlers.onError(new Error("ws died"));
    });
    // Assistant preview was NOT wiped — sidecar was empty, so we kept what we had.
    expect(result.current.pendingTurn.assistant).toBe("partial reply");
    expect(result.current.pendingTurn.error).toMatch(/ws died/);
  });

  it("attaches inter-tool prose to the tool as its reasoning, keeps the final answer separate", () => {
    const { result } = renderHook(() => useChatSend({ profile: "doc" }));
    act(() => result.current.send("hi"));
    act(() => lastStreamHandlers.onFrame({ event: "session_start", session_id: "sess-1" }));
    act(() => lastStreamHandlers.onFrame({ event: "assistant_delta", text: "Let me investigate." }));
    act(() => lastStreamHandlers.onFrame({ event: "tool_start", tool_id: "t1", name: "research" }));
    expect(result.current.pendingTurn.tools[0].reasoning).toBe("Let me investigate.");
    expect(result.current.pendingTurn.reasoning).toBe("");
    expect(result.current.pendingTurn.assistant).toBe("");
    act(() => lastStreamHandlers.onFrame({ event: "reply", text: "The answer." }));
    expect(result.current.pendingTurn.assistant).toBe("The answer.");
    expect(result.current.pendingTurn.tools[0].reasoning).toBe("Let me investigate.");
  });

  it("stamps at on tool_start and duration_s on tool_end so per-step seconds show live", () => {
    const { result } = renderHook(() => useChatSend({ profile: "doc" }));
    act(() => result.current.send("hi"));
    act(() => lastStreamHandlers.onFrame({ event: "session_start", session_id: "sess-1" }));
    act(() => lastStreamHandlers.onFrame({ event: "tool_start", tool_id: "t1", name: "search" }));
    expect(typeof result.current.pendingTurn.tools[0].at).toBe("number");
    act(() => lastStreamHandlers.onFrame({ event: "tool_end", tool_id: "t1", ok: true, output: "done" }));
    expect(result.current.pendingTurn.tools[0].duration_s).toBeGreaterThanOrEqual(0);
  });

  it("prefers the daemon's started_at and duration_s over local clocks", () => {
    const { result } = renderHook(() => useChatSend({ profile: "doc" }));
    act(() => result.current.send("hi"));
    act(() => lastStreamHandlers.onFrame({ event: "tool_start", tool_id: "t1", name: "terminal", started_at: 1700000000.5 }));
    expect(result.current.pendingTurn.tools[0].at).toBe(1700000000.5);
    act(() => lastStreamHandlers.onFrame({ event: "tool_end", tool_id: "t1", ok: false, output: "boom", duration_s: 4.1 }));
    expect(result.current.pendingTurn.tools[0].duration_s).toBe(4.1);
    expect(result.current.pendingTurn.tools[0].ok).toBe(false);
  });

  it("reasoning_done closes the live reasoning and records its seconds", async () => {
    const { result } = renderHook(() => useChatSend({ profile: "doc" }));
    act(() => result.current.send("hi"));
    act(() => lastStreamHandlers.onFrame({ event: "reasoning_delta", text: "Weighing it." }));
    await act(async () => { await new Promise((r) => setTimeout(r, 20)); });
    expect(result.current.pendingTurn.reasoningOpen).toBe(true);
    act(() => lastStreamHandlers.onFrame({ event: "reasoning_delta", text: " Done." }));
    act(() => lastStreamHandlers.onFrame({ event: "reasoning_done", seconds: 6.8 }));
    await act(async () => { await new Promise((r) => setTimeout(r, 20)); });
    expect(result.current.pendingTurn.reasoningOpen).toBe(false);
    expect(result.current.pendingTurn.reasoning).toBe("Weighing it. Done.");
    expect(result.current.pendingTurn.reasoned_s).toBe(6.8);
  });

  it("records each live reasoning span against the tool that followed it, like the stored turn", async () => {
    const { result } = renderHook(() => useChatSend({ profile: "doc" }));
    act(() => result.current.send("hi"));
    act(() => lastStreamHandlers.onFrame({ event: "reasoning_delta", text: "plan" }));
    act(() => lastStreamHandlers.onFrame({ event: "reasoning_done", seconds: 3 }));
    act(() => lastStreamHandlers.onFrame({ event: "tool_start", tool_id: "t1", name: "read" }));
    act(() => lastStreamHandlers.onFrame({ event: "tool_end", tool_id: "t1", ok: true }));
    act(() => lastStreamHandlers.onFrame({ event: "reasoning_delta", text: "wrap up" }));
    act(() => lastStreamHandlers.onFrame({ event: "reasoning_done", seconds: 1.5 }));
    await act(async () => { await new Promise((r) => setTimeout(r, 20)); });
    expect(result.current.pendingTurn.reasoning_spans).toEqual([
      { seconds: 3, before_tool: 0 },
      { seconds: 1.5, before_tool: 1 },
    ]);
  });

  it("an answer delta closes live reasoning when an older daemon sends no reasoning_done", async () => {
    const { result } = renderHook(() => useChatSend({ profile: "doc" }));
    act(() => result.current.send("hi"));
    act(() => lastStreamHandlers.onFrame({ event: "reasoning_delta", text: "Hmm." }));
    await act(async () => { await new Promise((r) => setTimeout(r, 20)); });
    act(() => lastStreamHandlers.onFrame({ event: "assistant_delta", text: "Answer" }));
    await act(async () => { await new Promise((r) => setTimeout(r, 20)); });
    expect(result.current.pendingTurn.reasoningOpen).toBe(false);
    expect(result.current.pendingTurn.reasoned_s).toBeUndefined();
  });

  it("a simple answer streams live into the answer bubble (no tool, no thinking)", async () => {
    const { result } = renderHook(() => useChatSend({ profile: "doc" }));
    act(() => result.current.send("hi"));
    act(() => lastStreamHandlers.onFrame({ event: "session_start", session_id: "sess-1" }));
    act(() => lastStreamHandlers.onFrame({ event: "assistant_delta", text: "hello there" }));
    await act(async () => { await new Promise((r) => setTimeout(r, 50)); });
    expect(result.current.pendingTurn.assistant).toBe("hello there");
    expect(result.current.pendingTurn.reasoning).toBe("");
  });
});

it("keeps the unsaved peer answer instead of replaying the previous turn", async () => {
  const { RpcError } = await import("../lib/rpc.js");
  mockCall.mockResolvedValueOnce({ events: [
    { frame: { event: "reply", text: "previous" } },
    { frame: { event: "done" } },
  ] });
  const { result } = renderHook(() => useChatSend({ profile: "doc", sessionId: "s-1" }));
  act(() => result.current.send("@bob hi"));
  act(() => lastStreamHandlers.onFrame({ event: "reply", text: "answer", session_id: "s-1" }));
  await act(async () => {
    await lastStreamHandlers.onError(new RpcError(-32003, "not saved", { code: "save_failed" }));
  });
  expect(result.current.pendingTurn.assistant).toBe("answer");
  expect(result.current.pendingTurn.error).toContain("not saved");
  expect(mockCall).not.toHaveBeenCalled();
});

it("keeps a recovered unsaved answer and reports the save failure", async () => {
  mockCall.mockResolvedValueOnce({ events: [
    { request_id: "wire-id", frame: { event: "reply", text: "answer", session_id: "s" } },
    { request_id: "wire-id", frame: { event: "error", code: "save_failed", text: "not saved" } },
    { request_id: "wire-id", frame: { event: "done" } },
  ] });
  const onCompleted = vi.fn();
  const { result } = renderHook(() => useChatSend({ profile: "doc", sessionId: "s", onCompleted }));
  act(() => result.current.send("hi"));
  lastStreamHandle.requestId = "wire-id";
  await act(async () => lastStreamHandlers.onError(new Error("ws died")));
  expect(result.current.pendingTurn).toMatchObject({ assistant: "answer", error: "not saved", pending: false });
  expect(onCompleted).toHaveBeenCalledWith(expect.objectContaining({ ok: false, recovered: true }));
});

it("does not recover another request's save failure", async () => {
  mockCall.mockResolvedValueOnce({ events: [
    { request_id: "old", frame: { event: "reply", text: "previous" } },
    { request_id: "old", frame: { event: "error", code: "save_failed", text: "not saved" } },
    { request_id: "old", frame: { event: "done" } },
  ] });
  const { result } = renderHook(() => useChatSend({ profile: "doc", sessionId: "s" }));
  act(() => result.current.send("hi"));
  await act(async () => lastStreamHandlers.onError(new Error("ws died")));
  expect(result.current.pendingTurn.assistant).not.toBe("previous");
  expect(result.current.pendingTurn.error).toContain("ws died");
});
