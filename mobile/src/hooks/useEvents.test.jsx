import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { act, render, waitFor } from "@testing-library/react";

// Mutable handles wired through the mocked EndpointContext so each test can
// drive the simulated daemon.
let mockEndpoint;
let mockCall;
let mockCallStream;
let lastStreamHandlers;
let lastStreamHandle;
let streamCallCount;
let appStateListener;
let appStateNow = "active";

vi.mock("../lib/EndpointContext", () => ({
  useEndpoint: () => ({ endpoint: mockEndpoint, call: mockCall, callStream: mockCallStream }),
}));

// Overrides the setup-level shim: tests below need to fire AppState transitions.
vi.mock("react-native", () => ({
  Platform: { OS: "ios", select: (sel) => sel?.ios ?? sel?.default },
  Linking: { openURL: vi.fn(async () => true) },
  AppState: {
    get currentState() { return appStateNow; },
    addEventListener: (_type, cb) => {
      appStateListener = cb;
      return { remove: () => { appStateListener = null; } };
    },
  },
}));

const { EventsProvider, useEventEffect } = await import("./useEvents.jsx");

function Recorder({ kinds, sink }) {
  useEventEffect(kinds, (ev) => sink.push(ev));
  return null;
}

function mount(kinds, sink) {
  return render(
    <EventsProvider>
      <Recorder kinds={kinds} sink={sink} />
    </EventsProvider>,
  );
}

function freshStream() {
  lastStreamHandle = { cancel: vi.fn() };
  return lastStreamHandle;
}

beforeEach(() => {
  appStateListener = null;
  appStateNow = "active";
  mockEndpoint = { id: "alpha", ip: "10.0.0.1", port: 49200 };
  streamCallCount = 0;
  lastStreamHandlers = null;
  mockCall = vi.fn(async () => ({ events: [] }));
  mockCallStream = vi.fn((_method, _params, handlers) => {
    streamCallCount += 1;
    lastStreamHandlers = handlers;
    return freshStream();
  });
});

afterEach(() => {
  vi.useRealTimers();
});

describe("useEvents handshake + anchor", () => {
  it("first connect anchors at next_seq and does NOT backfill", async () => {
    mount("noise", []);
    await waitFor(() => expect(mockCallStream).toHaveBeenCalled());
    await act(async () => {
      lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 42 });
    });
    expect(mockCall).not.toHaveBeenCalled();
  });

  it("announces every handshake as stream.connected, first connect and reconnect alike", async () => {
    const sink = [];
    mount("stream.connected", sink);
    await waitFor(() => expect(mockCallStream).toHaveBeenCalled());
    await act(async () => {
      lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 5 });
    });
    expect(sink.map((ev) => ev.event)).toEqual(["stream.connected"]);
    await act(async () => {
      lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 9 });
    });
    expect(sink.map((ev) => ev.event)).toEqual(["stream.connected", "stream.connected"]);
  });

  it("subsequent reconnect backfills via host.events.history", async () => {
    vi.useFakeTimers();
    const sink = [];
    mount("wg.post", sink);
    await vi.waitFor(() => expect(mockCallStream).toHaveBeenCalled());

    await act(async () => {
      lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 10 });
      lastStreamHandlers.onFrame({ event: "wg.post", seq: 11, data: { wg_id: "a" } });
    });
    expect(sink).toHaveLength(1);

    mockCall.mockResolvedValueOnce({
      events: [{ event: "wg.post", seq: 12, data: { wg_id: "a" } }],
      next_seq: 13,
    });

    await act(async () => {
      lastStreamHandlers.onDone();
      await vi.advanceTimersByTimeAsync(1100);
    });
    expect(streamCallCount).toBe(2);

    await act(async () => {
      lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 13 });
      await Promise.resolve();
    });
    await vi.waitFor(() => expect(mockCall).toHaveBeenCalledWith(
      "host.events.history",
      expect.objectContaining({ after_seq: 11 }),
    ));
    await vi.waitFor(() => expect(sink).toHaveLength(2));
    expect(sink[1].seq).toBe(12);
  });
});

describe("useEvents dedupe", () => {
  it("ignores a seq seen via live and replayed via backfill", async () => {
    vi.useFakeTimers();
    const sink = [];
    mount("wg.post", sink);
    await vi.waitFor(() => expect(mockCallStream).toHaveBeenCalled());

    await act(async () => {
      lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 5 });
      lastStreamHandlers.onFrame({ event: "wg.post", seq: 6, data: { wg_id: "a" } });
    });
    expect(sink).toHaveLength(1);

    mockCall.mockResolvedValueOnce({
      events: [
        { event: "wg.post", seq: 6, data: { wg_id: "a" } },
        { event: "wg.post", seq: 7, data: { wg_id: "a" } },
      ],
      next_seq: 8,
    });

    await act(async () => {
      lastStreamHandlers.onDone();
      await vi.advanceTimersByTimeAsync(1100);
    });

    await act(async () => {
      lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 8 });
      await Promise.resolve();
    });
    await vi.waitFor(() => expect(sink).toHaveLength(2));
    expect(sink.map((e) => e.seq)).toEqual([6, 7]);
  });
});

describe("useEvents reconnect backoff", () => {
  it("re-subscribes after onError using exponential backoff", async () => {
    vi.useFakeTimers();
    mount("noise", []);
    await vi.waitFor(() => expect(streamCallCount).toBe(1));

    await act(async () => {
      lastStreamHandlers.onError(new Error("ws closed"));
      await vi.advanceTimersByTimeAsync(1100);
    });
    expect(streamCallCount).toBe(2);
  });
});

describe("useEvents endpoint swap", () => {
  // Harness assigns mockEndpoint synchronously in the render body BEFORE
  // returning the provider. That way useEndpoint() sees the right value on
  // the same render that mounts EventsProvider — no useEffect race.
  function Harness({ endpoint, sink = [] }) {
    mockEndpoint = endpoint;
    return (
      <EventsProvider>
        <Recorder kinds="wg.post" sink={sink} />
      </EventsProvider>
    );
  }

  it("resets the seq cursor when the active daemon changes", async () => {
    const { rerender } = render(<Harness endpoint={{ id: "alpha" }} />);
    await waitFor(() => expect(streamCallCount).toBe(1));

    await act(async () => {
      lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 10 });
      lastStreamHandlers.onFrame({ event: "wg.post", seq: 11, data: {} });
    });

    rerender(<Harness endpoint={{ id: "beta" }} />);
    await waitFor(() => expect(streamCallCount).toBe(2));
    mockCall.mockClear();

    await act(async () => {
      lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 50 });
    });
    // Anchor-only: a fresh daemon has no shared seqs to backfill.
    expect(mockCall).not.toHaveBeenCalled();
  });

  // A `host.events.history` in flight when the endpoint swaps must NOT fan
  // out — its events belong to a different daemon's sequence space. Without
  // the post-await `cancelled` check inside backfill(), those events leak
  // through into listeners of the new endpoint.
  it("a stale backfill resolving AFTER endpoint swap does not fanOut", async () => {
    vi.useFakeTimers();
    const sink = [];
    const { rerender } = render(<Harness endpoint={{ id: "alpha" }} sink={sink} />);
    await vi.waitFor(() => expect(streamCallCount).toBe(1));

    // Bring the cursor off zero so the next `subscribed` triggers backfill.
    await act(async () => {
      lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 10 });
      lastStreamHandlers.onFrame({ event: "wg.post", seq: 11, data: {} });
    });
    expect(sink).toHaveLength(1);

    // Make the upcoming history call hang until we resolve it manually.
    let resolveBackfill;
    mockCall.mockImplementationOnce(
      () => new Promise((r) => { resolveBackfill = r; }),
    );

    // Drop stream → reconnect → subscribed triggers backfill (now hanging).
    await act(async () => {
      lastStreamHandlers.onDone();
      await vi.advanceTimersByTimeAsync(1100);
    });
    expect(streamCallCount).toBe(2);
    await act(async () => {
      lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 13 });
    });

    // Swap to a different daemon WHILE backfill is still in flight.
    rerender(<Harness endpoint={{ id: "beta" }} sink={sink} />);
    await vi.waitFor(() => expect(streamCallCount).toBe(3));

    // Now the old daemon's response finally lands.
    await act(async () => {
      resolveBackfill({
        events: [{ event: "wg.post", seq: 12, data: { wg_id: "x" } }],
        next_seq: 13,
      });
      // Let the awaited microtask + state set flush.
      await Promise.resolve();
      await Promise.resolve();
    });

    // Stale backfill must not leak into the new endpoint's listener.
    expect(sink).toHaveLength(1);
    expect(sink[0].seq).toBe(11);
  });
});

describe("useEvents probe identity churn", () => {
  // Mirrors a probeAll pass: endpoint, call and callStream all arrive as new identities though the coordinates are unchanged.
  function Harness({ url, token, sink = [] }) {
    mockEndpoint = { id: "alpha", url, token };
    mockCall = vi.fn(async () => ({ events: [] }));
    mockCallStream = vi.fn((_method, _params, handlers) => {
      streamCallCount += 1;
      lastStreamHandlers = handlers;
      return freshStream();
    });
    return (
      <EventsProvider>
        <Recorder kinds="wg.post" sink={sink} />
      </EventsProvider>
    );
  }

  it("a value-identical re-probe keeps the stream open and the cursor intact", async () => {
    const sink = [];
    const { rerender } = render(
      <Harness url="ws://10.0.0.1:49200" token="t1" sink={sink} />,
    );
    await waitFor(() => expect(streamCallCount).toBe(1));
    const firstHandle = lastStreamHandle;

    await act(async () => {
      lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 10 });
      lastStreamHandlers.onFrame({ event: "wg.post", seq: 11, data: {} });
    });
    expect(sink).toHaveLength(1);

    rerender(<Harness url="ws://10.0.0.1:49200" token="t1" sink={sink} />);
    rerender(<Harness url="ws://10.0.0.1:49200" token="t1" sink={sink} />);

    expect(streamCallCount).toBe(1);
    expect(firstHandle.cancel).not.toHaveBeenCalled();

    await act(async () => {
      lastStreamHandlers.onFrame({ event: "wg.post", seq: 11, data: {} });
      lastStreamHandlers.onFrame({ event: "wg.post", seq: 12, data: {} });
    });
    expect(sink.map((e) => e.seq)).toEqual([11, 12]);
  });

  it("a rotated token reconnects and resets the cursor", async () => {
    const sink = [];
    const { rerender } = render(
      <Harness url="ws://10.0.0.1:49200" token="t1" sink={sink} />,
    );
    await waitFor(() => expect(streamCallCount).toBe(1));

    await act(async () => {
      lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 10 });
      lastStreamHandlers.onFrame({ event: "wg.post", seq: 11, data: {} });
    });

    rerender(<Harness url="ws://10.0.0.1:49200" token="t2" sink={sink} />);
    await waitFor(() => expect(streamCallCount).toBe(2));

    await act(async () => {
      lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 50 });
    });
    expect(mockCall).not.toHaveBeenCalled();
  });

  function LegacyHarness({ ip, port, token, sink = [] }) {
    mockEndpoint = { id: "alpha", ip, port, token };
    mockCall = vi.fn(async () => ({ events: [] }));
    mockCallStream = vi.fn((_method, _params, handlers) => {
      streamCallCount += 1;
      lastStreamHandlers = handlers;
      return freshStream();
    });
    return (
      <EventsProvider>
        <Recorder kinds="wg.post" sink={sink} />
      </EventsProvider>
    );
  }

  it("a moved daemon stored as ip/port reconnects and resets the cursor too", async () => {
    const sink = [];
    const { rerender } = render(
      <LegacyHarness ip="10.0.0.1" port={49200} token="t1" sink={sink} />,
    );
    await waitFor(() => expect(streamCallCount).toBe(1));

    await act(async () => {
      lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 10 });
      lastStreamHandlers.onFrame({ event: "wg.post", seq: 11, data: {} });
    });

    rerender(<LegacyHarness ip="100.99.29.84" port={49200} token="t1" sink={sink} />);
    await waitFor(() => expect(streamCallCount).toBe(2));

    await act(async () => {
      lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 50 });
    });
    expect(mockCall).not.toHaveBeenCalled();
  });

  it("a value-identical re-probe of an ip/port daemon keeps the stream open", async () => {
    const sink = [];
    const { rerender } = render(
      <LegacyHarness ip="10.0.0.1" port={49200} token="t1" sink={sink} />,
    );
    await waitFor(() => expect(streamCallCount).toBe(1));
    const firstHandle = lastStreamHandle;

    rerender(<LegacyHarness ip="10.0.0.1" port={49200} token="t1" sink={sink} />);

    expect(streamCallCount).toBe(1);
    expect(firstHandle.cancel).not.toHaveBeenCalled();
  });

  it("a moved daemon url reconnects and resets the cursor", async () => {
    const sink = [];
    const { rerender } = render(
      <Harness url="ws://10.0.0.1:49200" token="t1" sink={sink} />,
    );
    await waitFor(() => expect(streamCallCount).toBe(1));

    await act(async () => {
      lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 10 });
      lastStreamHandlers.onFrame({ event: "wg.post", seq: 11, data: {} });
    });

    rerender(<Harness url="ws://100.99.29.84:49200" token="t1" sink={sink} />);
    await waitFor(() => expect(streamCallCount).toBe(2));

    await act(async () => {
      lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 50 });
    });
    expect(mockCall).not.toHaveBeenCalled();
  });
});

describe("useEvents keepalive", () => {
  it("never fans out 'ping' frames, even to a ping subscriber", async () => {
    const sink = [];
    mount("ping", sink);
    await waitFor(() => expect(mockCallStream).toHaveBeenCalled());
    await act(async () => {
      lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 1 });
      lastStreamHandlers.onFrame({ event: "ping" });
    });
    expect(sink).toHaveLength(0);
  });
});

describe("useEvents stream watchdog", () => {
  it("a silent stream (no frames, no pings) is force-reconnected after ~75s", async () => {
    vi.useFakeTimers();
    mount("noise", []);
    await vi.waitFor(() => expect(mockCallStream).toHaveBeenCalled());
    await act(async () => {
      lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 1 });
    });
    expect(streamCallCount).toBe(1);
    const firstHandle = lastStreamHandle;

    await act(async () => {
      await vi.advanceTimersByTimeAsync(85_000);
    });
    expect(firstHandle.cancel).toHaveBeenCalled();
    expect(streamCallCount).toBe(2);
  });

  it("daemon pings keep the stream alive past the stale threshold", async () => {
    vi.useFakeTimers();
    mount("noise", []);
    await vi.waitFor(() => expect(mockCallStream).toHaveBeenCalled());
    await act(async () => {
      lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 1 });
    });

    for (let i = 0; i < 5; i += 1) {
      await act(async () => {
        await vi.advanceTimersByTimeAsync(25_000);
        lastStreamHandlers.onFrame({ event: "ping" });
      });
    }
    expect(streamCallCount).toBe(1);
  });
});

describe("useEvents AppState resume", () => {
  it("foreground resume past RESUME_STALE_MS reconnects immediately", async () => {
    vi.useFakeTimers();
    mount("noise", []);
    await vi.waitFor(() => expect(mockCallStream).toHaveBeenCalled());
    await act(async () => {
      lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 1 });
    });
    const firstHandle = lastStreamHandle;

    // Past the 30s resume threshold but under the 75s watchdog one.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(40_000);
    });
    expect(streamCallCount).toBe(1);

    await act(async () => {
      appStateListener?.("active");
    });
    expect(firstHandle.cancel).toHaveBeenCalled();
    expect(streamCallCount).toBe(2);
  });

  it("foreground resume with a fresh stream does NOT reconnect", async () => {
    vi.useFakeTimers();
    mount("noise", []);
    await vi.waitFor(() => expect(mockCallStream).toHaveBeenCalled());
    await act(async () => {
      lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 1 });
      await vi.advanceTimersByTimeAsync(5_000);
    });

    await act(async () => {
      appStateListener?.("active");
    });
    expect(streamCallCount).toBe(1);
  });

  it("non-active transitions never reconnect", async () => {
    vi.useFakeTimers();
    mount("noise", []);
    await vi.waitFor(() => expect(mockCallStream).toHaveBeenCalled());
    await act(async () => {
      lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 1 });
      await vi.advanceTimersByTimeAsync(40_000);
    });

    await act(async () => {
      appStateListener?.("background");
      appStateListener?.("inactive");
    });
    expect(streamCallCount).toBe(1);
  });
});

describe("EventsProvider re-render hygiene", () => {
  it("keeps a stable context value across events so consumers don't re-render (no dead `last` state)", async () => {
    const { useEvents } = await import("./useEvents.jsx");
    const seen = [];
    function Capture() {
      const ctx = useEvents();
      seen.push(ctx);
      return null;
    }
    render(
      <EventsProvider>
        <Capture />
      </EventsProvider>,
    );
    await waitFor(() => expect(mockCallStream).toHaveBeenCalled());
    const rendersBefore = seen.length;
    await act(async () => {
      lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 1 });
      lastStreamHandlers.onFrame({ event: "wg.post", seq: 2, data: { profile: "x" } });
      lastStreamHandlers.onFrame({ event: "session_changed", seq: 3, data: { profile: "x" } });
    });
    // Events must not re-render the provider's consumers.
    expect(seen.length).toBe(rendersBefore);
    expect(seen[0].last).toBeUndefined();
    expect(typeof seen[0].subscribe).toBe("function");
  });
});

describe("useEvents in the background", () => {
  async function moveTo(next) {
    appStateNow = next;
    await act(async () => { appStateListener(next); });
  }

  function BackgroundRecorder({ kinds, sink }) {
    useEventEffect(kinds, (ev) => sink.push(ev), { background: true });
    return null;
  }

  async function mountBoth(kinds) {
    const screen = [];
    const notifier = [];
    render(
      <EventsProvider>
        <Recorder kinds={kinds} sink={screen} />
        <BackgroundRecorder kinds={kinds} sink={notifier} />
      </EventsProvider>,
    );
    await waitFor(() => expect(mockCallStream).toHaveBeenCalled());
    await act(async () => { lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 1 }); });
    return { screen, notifier };
  }

  it("notifies at once and gives the screen its events when the app comes back, once and in order", async () => {
    const { screen, notifier } = await mountBoth(["approval.request", "session_changed"]);
    await moveTo("background");
    await act(async () => {
      lastStreamHandlers.onFrame({ event: "approval.request", seq: 2, data: { request_id: "r1" } });
      lastStreamHandlers.onFrame({ event: "session_changed", seq: 3, data: { profile: "doc" } });
    });
    expect(notifier.map((ev) => ev.seq)).toEqual([2, 3]);
    expect(screen).toEqual([]);

    await moveTo("active");
    expect(screen.map((ev) => ev.seq)).toEqual([2, 3]);
    expect(notifier.map((ev) => ev.seq)).toEqual([2, 3]);

    await act(async () => { lastStreamHandlers.onFrame({ event: "session_changed", seq: 4, data: { profile: "doc" } }); });
    expect(screen.map((ev) => ev.seq)).toEqual([2, 3, 4]);
    expect(notifier.map((ev) => ev.seq)).toEqual([2, 3, 4]);
  });

  it("holds one copy of an event that repeats for the same thing once the buffer is full", async () => {
    const { screen } = await mountBoth(["session_changed", "stream.connected"]);
    await moveTo("background");
    await act(async () => {
      for (let i = 0; i < 1200; i += 1) lastStreamHandlers.onFrame({ event: "session_changed", seq: 2 + i, data: { profile: "doc", id: `s${i % 3}` } });
    });
    screen.length = 0;
    await moveTo("active");
    expect(screen.some((ev) => ev.event === "stream.connected")).toBe(false);
    expect(screen.length).toBeLessThanOrEqual(500);
    expect(new Set(screen.map((ev) => ev.data.id))).toEqual(new Set(["s0", "s1", "s2"]));
    expect(screen[screen.length - 1].seq).toBe(1201);
  });

  it("replays one reconnect for any number of reconnects in the background", async () => {
    const { screen } = await mountBoth(["stream.connected"]);
    screen.length = 0;
    await moveTo("background");
    await act(async () => {
      lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 1 });
      lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 1 });
      lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 1 });
    });
    expect(screen).toEqual([]);
    await moveTo("active");
    expect(screen.map((ev) => ev.event)).toEqual(["stream.connected"]);
  });

  it("holds events while the app is inactive and releases them when it is active again", async () => {
    const { screen } = await mountBoth(["session_changed"]);
    await moveTo("inactive");
    await act(async () => { lastStreamHandlers.onFrame({ event: "session_changed", seq: 2, data: { profile: "doc" } }); });
    expect(screen).toEqual([]);
    await moveTo("active");
    expect(screen.map((ev) => ev.seq)).toEqual([2]);
  });

  it("keeps every request through a long absence and tells the screen to reload the rest", async () => {
    const { screen } = await mountBoth(["approval.request", "session_changed", "stream.connected"]);
    await moveTo("background");
    await act(async () => {
      lastStreamHandlers.onFrame({ event: "approval.request", seq: 2, data: { request_id: "r1" } });
      for (let i = 0; i < 600; i += 1) lastStreamHandlers.onFrame({ event: "session_changed", seq: 3 + i, data: { profile: "doc", id: `s${i}` } });
    });
    screen.length = 0;
    await moveTo("active");
    expect(screen[0].event).toBe("stream.connected");
    expect(screen.filter((ev) => ev.event === "approval.request")).toHaveLength(1);
    expect(screen.length).toBeLessThanOrEqual(501);
    expect(screen[screen.length - 1].seq).toBe(602);
  });

  it("drops what it held for one daemon when the connection changes", async () => {
    const screen = [];
    const view = render(
      <EventsProvider>
        <Recorder kinds={["session_changed"]} sink={screen} />
      </EventsProvider>,
    );
    await waitFor(() => expect(mockCallStream).toHaveBeenCalled());
    await act(async () => { lastStreamHandlers.onFrame({ event: "subscribed", next_seq: 1 }); });
    await moveTo("background");
    await act(async () => { lastStreamHandlers.onFrame({ event: "session_changed", seq: 2, data: { profile: "doc" } }); });
    mockEndpoint = { id: "beta", ip: "10.0.0.2", port: 49200 };
    view.rerender(
      <EventsProvider>
        <Recorder kinds={["session_changed"]} sink={screen} />
      </EventsProvider>,
    );
    await moveTo("active");
    expect(screen).toEqual([]);
  });

  it("gives the screen its events again if the return to the app was never announced", async () => {
    const { screen } = await mountBoth(["session_changed"]);
    await moveTo("background");
    await act(async () => { lastStreamHandlers.onFrame({ event: "session_changed", seq: 2, data: { profile: "doc" } }); });
    expect(screen).toEqual([]);
    appStateNow = "active";
    await act(async () => { lastStreamHandlers.onFrame({ event: "session_changed", seq: 3, data: { profile: "doc" } }); });
    expect(screen.map((ev) => ev.seq)).toEqual([2, 3]);
  });

  it("stamps each event with the phone's clock on arrival, whatever the daemon's clock says", async () => {
    const { screen } = await mountBoth(["session_changed"]);
    const before = Date.now();
    await act(async () => { lastStreamHandlers.onFrame({ event: "session_changed", seq: 2, at: before / 1000 - 3600, data: { profile: "doc" } }); });
    expect(screen[0].receivedAt).toBeGreaterThanOrEqual(before);
    await moveTo("background");
    await act(async () => { lastStreamHandlers.onFrame({ event: "session_changed", seq: 3, at: before / 1000 + 3600, data: { profile: "doc" } }); });
    const heldAt = Date.now();
    await new Promise((r) => setTimeout(r, 15));
    await moveTo("active");
    expect(screen[1].receivedAt).toBeLessThanOrEqual(heldAt);
  });
});

