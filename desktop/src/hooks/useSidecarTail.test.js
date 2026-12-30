import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { renderHook, act } from "@testing-library/react";
import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { _resetFollowSupport, useSidecarTail } from "./useSidecarTail.js";

let handlers;
const emit = (payload) => act(async () => {
  for (const h of handlers) h({ payload });
  await vi.advanceTimersByTimeAsync(60);
});
const followCalls = () => invoke.mock.calls.filter(([cmd]) => cmd === "chat_follow_stream").map(([, args]) => args);
const mount = (props = {}) => renderHook((p) => useSidecarTail(p), {
  initialProps: { profile: "a", sessionId: "s1", connectionId: "remote-b", active: true, ...props },
});
const frame = (followId, body) => ({ follow_id: followId, frame: body });

beforeEach(() => {
  vi.useFakeTimers();
  _resetFollowSupport();
  handlers = [];
  invoke.mockReset();
  invoke.mockImplementation(async () => null);
  listen.mockReset();
  listen.mockImplementation(async (name, fn) => {
    if (name === "chat-follow") handlers.push(fn);
    return () => { handlers = handlers.filter((h) => h !== fn); };
  });
});
afterEach(() => vi.useRealTimers());

describe("useSidecarTail", () => {
  it("returns null and opens nothing while inactive", async () => {
    const { result } = mount({ active: false });
    await act(async () => { await vi.advanceTimersByTimeAsync(3000); });
    expect(result.current).toBeNull();
    expect(invoke).not.toHaveBeenCalled();
  });

  it("follows the running turn as a stream and rebuilds it frame by frame", async () => {
    const { result } = mount();
    await act(async () => { await vi.advanceTimersByTimeAsync(5); });
    const [call] = followCalls();
    expect(call).toMatchObject({ profile: "a", sessionId: "s1", afterSeq: 0, connectionId: "remote-b" });
    await emit(frame(call.followId, { event: "follow_start", request_id: "rid-9", session_id: "s1" }));
    expect(result.current).toMatchObject({ requestId: "rid-9", tools: [] });
    await emit(frame(call.followId, { event: "tool_start", tool_id: "t1", name: "search", seq: 1, ts: 10 }));
    await emit(frame(call.followId, { event: "heartbeat" }));
    await emit(frame(call.followId, { event: "assistant_delta", text: "hel", seq: 2, ts: 11 }));
    await emit(frame(call.followId, { event: "assistant_delta", text: "lo", seq: 3, ts: 11 }));
    expect(result.current.tools.map((t) => t.name)).toEqual(["search"]);
    expect(result.current.assistant).toBe("hello");
    expect(invoke).not.toHaveBeenCalledWith("chat_events_since", expect.anything());
  });

  it("ignores frames of another follow", async () => {
    const { result } = mount();
    await act(async () => { await vi.advanceTimersByTimeAsync(5); });
    await emit(frame("someone-else", { event: "assistant_delta", text: "x", seq: 1 }));
    expect(result.current).toBeNull();
  });

  it("fires onDone once when the turn reaches done, and never reopens the stream", async () => {
    const onDone = vi.fn();
    mount({ onDone });
    await act(async () => { await vi.advanceTimersByTimeAsync(5); });
    const [call] = followCalls();
    await emit(frame(call.followId, { event: "reply", text: "ok", seq: 1 }));
    expect(onDone).not.toHaveBeenCalled();
    await emit(frame(call.followId, { event: "done", seq: 2 }));
    await emit({ follow_id: call.followId, end: true });
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    expect(onDone).toHaveBeenCalledTimes(1);
    expect(followCalls()).toHaveLength(1);
  });

  it.each([{ connectionId: "local" }, { sessionId: "s2" }, { profile: "b" }, { stub: { at: 8, user: "hello" } }])(
    "publishes the unsaved answer before refresh and scopes it to its stub %o", async (change) => {
      const stub = { at: 7, user: "hello" };
      const { result, rerender } = mount({ stub });
      await act(async () => { await vi.advanceTimersByTimeAsync(5); });
      const [{ followId }] = followCalls();
      act(() => {
        for (const body of [
          { event: "assistant_delta", text: "The answer" }, { event: "reply", text: "The answer" },
          { event: "error", text: "Not saved", code: "save_failed" }, { event: "done" },
        ]) for (const handler of handlers) handler({ payload: frame(followId, body) });
      });
      expect(result.current).toMatchObject({ assistant: "The answer", error: "Not saved", sawDone: true });
      const idle = { profile: "a", sessionId: "s1", connectionId: "remote-b", active: false, stub: { ...stub, unfinished: true } };
      rerender(idle);
      expect(result.current?.assistant).toBe("The answer");
      rerender({ ...idle, ...change });
      expect(result.current).toBeNull();
    },
  );

  it("refreshes when the daemon says the turn is over without a done frame", async () => {
    const onDone = vi.fn();
    mount({ onDone });
    await act(async () => { await vi.advanceTimersByTimeAsync(5); });
    const [call] = followCalls();
    await emit(frame(call.followId, { event: "follow_end", in_flight: false }));
    expect(onDone).toHaveBeenCalledTimes(1);
  });

  it("reopens a dropped stream from the last frame it has", async () => {
    const { result } = mount();
    await act(async () => { await vi.advanceTimersByTimeAsync(5); });
    const [first] = followCalls();
    await emit(frame(first.followId, { event: "assistant_delta", text: "one ", seq: 4 }));
    await emit({ follow_id: first.followId, end: true, error: "websocket closed by daemon" });
    await act(async () => { await vi.advanceTimersByTimeAsync(1600); });
    const second = followCalls()[1];
    expect(second.afterSeq).toBe(4);
    expect(second.followId).not.toBe(first.followId);
    await emit(frame(second.followId, { event: "assistant_delta", text: "two", seq: 5 }));
    expect(result.current.assistant).toBe("one two");
  });

  it("starts over when the session moved on to a new turn", async () => {
    const { result } = mount();
    await act(async () => { await vi.advanceTimersByTimeAsync(5); });
    const [first] = followCalls();
    await emit(frame(first.followId, { event: "assistant_delta", text: "old turn", seq: 7 }));
    await emit(frame(first.followId, { event: "follow_end", in_flight: true }));
    await emit({ follow_id: first.followId, end: true });
    expect(result.current.assistant).toBe("");
    await act(async () => { await vi.advanceTimersByTimeAsync(1600); });
    expect(followCalls()[1].afterSeq).toBe(0);
  });

  it("falls back to polling the sidecar on a daemon without host.chat.follow, and remembers it for the connection", async () => {
    invoke.mockImplementation(async (cmd, args) => {
      if (cmd !== "chat_events_since") return null;
      const all = [
        { seq: 1, frame: { event: "tool_start", tool_id: "t1", name: "search" } },
        { seq: 2, frame: { event: "tool_end", tool_id: "t1", ok: true, output: "ok" } },
      ];
      return { exists: true, next_seq: 2, events: all.filter((e) => e.seq > (args?.afterSeq ?? 0)) };
    });
    const first = mount();
    await act(async () => { await vi.advanceTimersByTimeAsync(5); });
    const [call] = followCalls();
    await emit(frame(call.followId, { error: { code: -32601, message: "method-not-found" } }));
    await emit({ follow_id: call.followId, end: true });
    await act(async () => { await vi.advanceTimersByTimeAsync(1300); });
    expect(first.result.current.tools[0].name).toBe("search");
    expect(invoke).toHaveBeenCalledWith("chat_events_since", expect.objectContaining({ sessionId: "s1", afterSeq: 2, connectionId: "remote-b" }));
    expect(followCalls()).toHaveLength(1);
    first.unmount();

    const again = mount({ sessionId: "s2" });
    await act(async () => { await vi.advanceTimersByTimeAsync(50); });
    expect(followCalls()).toHaveLength(1);
    expect(again.result.current.tools).toHaveLength(1);
    again.unmount();

    mount({ connectionId: "other" });
    await act(async () => { await vi.advanceTimersByTimeAsync(5); });
    expect(followCalls()).toHaveLength(2);
  });

  it("stops polling once the sidecar reaches done and fires onDone once", async () => {
    const onDone = vi.fn();
    invoke.mockImplementation(async (cmd, args) => {
      if (cmd !== "chat_events_since") return null;
      return (args?.afterSeq ?? 0) > 0
        ? { exists: true, events: [] }
        : { exists: true, events: [{ seq: 1, frame: { event: "reply", text: "x" } }, { seq: 2, frame: { event: "done" } }] };
    });
    mount({ onDone });
    await act(async () => { await vi.advanceTimersByTimeAsync(5); });
    const [call] = followCalls();
    await emit(frame(call.followId, { error: { code: -32601 } }));
    await act(async () => { await vi.advanceTimersByTimeAsync(6000); });
    expect(onDone).toHaveBeenCalledTimes(1);
    expect(invoke.mock.calls.filter(([cmd]) => cmd === "chat_events_since")).toHaveLength(1);
  });

  it("tells the bridge to stop the stream when the chat is left", async () => {
    const { unmount } = mount();
    await act(async () => { await vi.advanceTimersByTimeAsync(5); });
    const [call] = followCalls();
    unmount();
    expect(invoke).toHaveBeenCalledWith("chat_follow_stop", { followId: call.followId });
    expect(handlers).toHaveLength(0);
  });

  it("names the turn it holds when it reopens, and starts clean when the daemon answers with another turn", async () => {
    const { result } = mount();
    await act(async () => { await vi.advanceTimersByTimeAsync(5); });
    const [first] = followCalls();
    expect(first.turnRequestId).toBeNull();
    await emit(frame(first.followId, { event: "follow_start", request_id: "turn-a" }));
    await emit(frame(first.followId, { event: "tool_start", tool_id: "old", name: "old-turn-tool", seq: 5 }));
    await emit({ follow_id: first.followId, end: true, error: "dropped" });
    await act(async () => { await vi.advanceTimersByTimeAsync(1600); });
    const second = followCalls()[1];
    expect(second).toMatchObject({ afterSeq: 5, turnRequestId: "turn-a" });
    await emit(frame(second.followId, { event: "follow_start", request_id: "turn-b" }));
    await emit(frame(second.followId, { event: "tool_start", tool_id: "new", name: "new-turn-tool", seq: 1 }));
    expect(result.current.requestId).toBe("turn-b");
    expect(result.current.tools.map((t) => t.name)).toEqual(["new-turn-tool"]);
  });

  it("refreshes the transcript when the session moved on, so the finished turn's reply shows", async () => {
    const onDone = vi.fn();
    mount({ onDone });
    await act(async () => { await vi.advanceTimersByTimeAsync(5); });
    const [call] = followCalls();
    await emit(frame(call.followId, { event: "follow_end", in_flight: true }));
    expect(onDone).toHaveBeenCalledTimes(1);
    await emit({ follow_id: call.followId, end: true });
    await act(async () => { await vi.advanceTimersByTimeAsync(1600); });
    expect(followCalls()).toHaveLength(2);
  });

  it("while polling, learns the turn's request id for Stop and finishes when the daemon says nothing runs", async () => {
    const onDone = vi.fn();
    let round = 0;
    invoke.mockImplementation(async (cmd) => {
      if (cmd !== "chat_events_since") return null;
      round += 1;
      return round === 1
        ? { exists: true, in_flight: true, events: [{ seq: 1, request_id: "rid-poll", frame: { event: "assistant_delta", text: "half" } }] }
        : { exists: true, in_flight: false, events: [] };
    });
    const { result } = mount({ onDone });
    await act(async () => { await vi.advanceTimersByTimeAsync(5); });
    const [call] = followCalls();
    await emit(frame(call.followId, { error: { code: -32601 } }));
    await act(async () => { await vi.advanceTimersByTimeAsync(60); });
    expect(result.current.requestId).toBe("rid-poll");
    expect(onDone).not.toHaveBeenCalled();
    await act(async () => { await vi.advanceTimersByTimeAsync(1300); });
    expect(onDone).toHaveBeenCalledTimes(1);
  });

  it("tries the stream again ten minutes after a daemon lacked it, and polls when the bridge cannot listen", async () => {
    const first = mount();
    await act(async () => { await vi.advanceTimersByTimeAsync(5); });
    await emit(frame(followCalls()[0].followId, { error: { code: -32601 } }));
    first.unmount();
    await act(async () => { await vi.advanceTimersByTimeAsync(10 * 60 * 1000 + 1); });
    const again = mount({ sessionId: "s2" });
    await act(async () => { await vi.advanceTimersByTimeAsync(5); });
    expect(followCalls()).toHaveLength(2);
    again.unmount();

    listen.mockImplementation(async () => { throw new Error("no bridge"); });
    invoke.mockClear();
    mount({ sessionId: "s3", connectionId: "third" });
    await act(async () => { await vi.advanceTimersByTimeAsync(20); });
    expect(invoke).toHaveBeenCalledWith("chat_events_since", expect.objectContaining({ sessionId: "s3" }));
  });

  it("while polling, starts over from the first frame when the records belong to a new turn", async () => {
    let round = 0;
    invoke.mockImplementation(async (cmd, args) => {
      if (cmd !== "chat_events_since") return null;
      round += 1;
      if (round === 1) return { exists: true, in_flight: true, events: [{ seq: 5, request_id: "turn-a", frame: { event: "assistant_delta", text: "old" } }] };
      if (round === 2) return { exists: true, in_flight: true, events: [{ seq: 6, request_id: "turn-b", frame: { event: "assistant_delta", text: "late" } }] };
      if (args.afterSeq === 0) return { exists: true, in_flight: true, events: [{ seq: 1, request_id: "turn-b", frame: { event: "assistant_delta", text: "new" } }] };
      return { exists: true, in_flight: true, events: [] };
    });
    const { result } = mount();
    await act(async () => { await vi.advanceTimersByTimeAsync(5); });
    await emit(frame(followCalls()[0].followId, { error: { code: -32601 } }));
    await act(async () => { await vi.advanceTimersByTimeAsync(60); });
    expect(result.current.assistant).toBe("old");
    await act(async () => { await vi.advanceTimersByTimeAsync(1400); });
    expect(result.current).toMatchObject({ assistant: "new", requestId: "turn-b" });
  });
});
