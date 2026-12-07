import { describe, it, expect, beforeEach, vi } from "vitest";
import { act, render, waitFor } from "@testing-library/react";

// Spy on the pieces we care about. setActive must drop the previous endpoint's
// pooled WS; forget must drop only the target's pool; rpc.call routes to the
// active endpoint.
const drops = [];
const callSpy = vi.fn(async () => ({}));
const callStreamSpy = vi.fn(() => ({ cancel: vi.fn() }));
const clearImageCacheSpy = vi.fn();

vi.mock("./rpc", () => ({
  call: (...args) => callSpy(...args),
  callStream: (...args) => callStreamSpy(...args),
  dropEndpointPool: (endpoint) => { drops.push(endpoint?.id ?? null); },
}));

vi.mock("../hooks/useCachedImage", () => ({
  clearImageCache: () => clearImageCacheSpy(),
}));

// Mutable store state — each test resets in beforeEach.
let storeState;
const storeMutations = [];

vi.mock("./store", () => ({
  loadConnections: async () => structuredClone(storeState),
  saveConnection: async (conn, options) => {
    storeMutations.push({ op: "save", conn, ...(options ? { options } : {}) });
    const existing = storeState.connections.findIndex((c) => c.id === conn.id);
    if (existing >= 0) storeState.connections[existing] = conn;
    else storeState.connections.push(conn);
    if (!storeState.active_id) storeState.active_id = conn.id;
  },
  renameConnection: async (id, name) => {
    storeMutations.push({ op: "rename", id, name });
    const conn = storeState.connections.find((c) => c.id === id);
    if (!conn) throw new Error(`unknown connection: ${id}`);
    conn.name = name;
    return structuredClone(storeState);
  },
  removeConnection: async (id) => {
    storeMutations.push({ op: "remove", id });
    storeState.connections = storeState.connections.filter((c) => c.id !== id);
    if (storeState.active_id === id) {
      storeState.active_id = storeState.connections[0]?.id ?? null;
    }
  },
  setActiveConnection: async (id) => {
    storeMutations.push({ op: "active", id });
    storeState.active_id = id;
  },
  clearAll: async () => {
    storeMutations.push({ op: "clear" });
    storeState = { v: 1, active_id: null, connections: [] };
  },
  setDeviceIds: async (map) => {
    storeMutations.push({ op: "setDeviceIds", count: map.size });
    for (const conn of storeState.connections) {
      const next = map.get(conn.id);
      if (next) conn.deviceId = next;
    }
    return structuredClone(storeState);
  },
  rolesFromConnections: (connections) => {
    const m = new Map();
    for (const c of connections ?? []) {
      if (c?.id && typeof c.role === "string") m.set(c.id, c.role);
    }
    return m;
  },
  setIdentity: async (map) => {
    storeMutations.push({ op: "setIdentity", count: map.size });
    for (const conn of storeState.connections) {
      const next = map.get(conn.id);
      if (next?.connectionId) conn.connectionId = next.connectionId;
      if (next?.ownDeviceId) conn.ownDeviceId = next.ownDeviceId;
    }
    return structuredClone(storeState);
  },
  setRoles: async (map) => {
    storeMutations.push({ op: "setRoles", count: map.size });
    for (const conn of storeState.connections) {
      const next = map.get(conn.id);
      if (next) conn.role = next;
    }
    return structuredClone(storeState);
  },
}));

// Probe returns whatever the test sets. Default: every connection is online.
let probeResults = new Map();
const probeCalls = [];
vi.mock("./probe", () => ({
  probe: async (endpoint) => {
    probeCalls.push(endpoint.id);
    return probeResults.get(endpoint.id) ?? { status: "online", version: "0.4.54", deviceId: null };
  },
  probeAll: async (connections) => {
    const status = new Map();
    const versions = new Map();
    const updates = new Map();
    const deviceIds = new Map();
    const identities = new Map();
    for (const c of connections) {
      const r = probeResults.get(c.id) ?? { status: "online", version: "0.4.54" };
      status.set(c.id, r.status);
      if (r.version) versions.set(c.id, r.version);
      if (r.updateAvailable) updates.set(c.id, r.updateAvailable);
      if (r.deviceId) deviceIds.set(c.id, r.deviceId);
      if (r.connectionId || r.ownDeviceId) identities.set(c.id, { connectionId: r.connectionId, ownDeviceId: r.ownDeviceId });
    }
    return { status, versions, updates, deviceIds, identities };
  },
}));

const { EndpointProvider, OFFLINE_BACKOFF_MS } = await import("./EndpointProvider.jsx");
const { AppState } = await import("react-native");
const { useEndpoint } = await import("./EndpointContext.jsx");
const { _resetDaemonDataCache, useWorkgroups } = await import("../hooks/useDaemonData.js");

beforeEach(() => {
  probeCalls.length = 0;
  drops.length = 0;
  storeMutations.length = 0;
  probeResults = new Map();
  callSpy.mockClear();
  callStreamSpy.mockClear();
  clearImageCacheSpy.mockClear();
  storeState = {
    v: 1,
    active_id: "alpha",
    connections: [
      { id: "alpha", name: "umbrel", ip: "100.0.0.1", port: 49200, token: "a", kind: "remote" },
      { id: "beta", name: "macbook", ip: "100.0.0.2", port: 49200, token: "b", kind: "remote" },
    ],
  };
});

function Harness({ captureRef }) {
  const ctx = useEndpoint();
  captureRef.current = ctx;
  return null;
}

async function mount() {
  const captureRef = { current: null };
  const utils = render(
    <EndpointProvider>
      <Harness captureRef={captureRef} />
    </EndpointProvider>,
  );
  await waitFor(() => expect(captureRef.current?.ready).toBe(true));
  return { ...utils, captureRef };
}

describe("EndpointProvider lifecycle", () => {
  it("call forwards per-call options (fetch timeout) to the rpc layer", async () => {
    const { captureRef } = await mount();
    callSpy.mockResolvedValueOnce({ ok: true });
    await captureRef.current.call("host.attachments.fetch", { path: "/x.pdf" }, { timeoutMs: 60_000 });
    expect(callSpy).toHaveBeenCalledWith(
      expect.objectContaining({ id: "alpha" }),
      "host.attachments.fetch",
      { path: "/x.pdf" },
      { timeoutMs: 60_000 },
    );
  });

  it("loads stored connections and probes ONLY the active endpoint on cold start", async () => {
    const { captureRef } = await mount();
    expect(captureRef.current.connections).toHaveLength(2);
    expect(captureRef.current.activeId).toBe("alpha");
    expect(captureRef.current.endpoint.id).toBe("alpha");
    expect(captureRef.current.probeState.get("alpha")).toBe("online");
    expect(captureRef.current.probeState.has("beta")).toBe(false);
    expect(captureRef.current.versionState.get("alpha")).toBe("0.4.54");
  });

  it("seeds roleState from persisted roles at cold start — the never-probed inactive connection's role is already known", async () => {
    storeState = {
      v: 1,
      active_id: "alpha",
      connections: [
        { id: "alpha", name: "umbrel", ip: "100.0.0.1", port: 49200, token: "a", kind: "remote", role: "admin" },
        { id: "beta", name: "macbook", ip: "100.0.0.2", port: 49200, token: "b", kind: "remote", role: "member" },
      ],
    };
    const { captureRef } = await mount();
    expect(captureRef.current.probeState.has("beta")).toBe(false);
    expect(captureRef.current.roleState.get("beta")).toBe("member");
    expect(captureRef.current.roleState.get("alpha")).toBe("admin");
  });

  it("marks a connection disabled without probing or removing it", async () => {
    const { captureRef } = await mount();

    act(() => captureRef.current.markConnectionStatus("alpha", "disabled"));

    expect(captureRef.current.probeState.get("alpha")).toBe("disabled");
    expect(captureRef.current.connections.some((c) => c.id === "alpha")).toBe(true);
  });

  it("setActive drops the previous endpoint's pool and writes the new active id", async () => {
    const { captureRef } = await mount();
    await act(async () => { await captureRef.current.setActive("beta"); });
    expect(drops).toEqual(["alpha"]);
    expect(storeMutations.some((m) => m.op === "active" && m.id === "beta")).toBe(true);
    expect(captureRef.current.activeId).toBe("beta");
    expect(captureRef.current.endpoint.id).toBe("beta");
  });

  it("setActive on the already-active id is a no-op — no pool drop, no store write", async () => {
    const { captureRef } = await mount();
    await act(async () => { await captureRef.current.setActive("alpha"); });
    expect(drops).toEqual([]);
    expect(storeMutations.some((m) => m.op === "active")).toBe(false);
    expect(captureRef.current.activeId).toBe("alpha");
  });

  it("setActive rejects an unknown id and leaves the active connection unchanged", async () => {
    const { captureRef } = await mount();
    await expect(
      act(async () => { await captureRef.current.setActive("ghost"); }),
    ).rejects.toThrow(/unknown connection/);
    expect(captureRef.current.activeId).toBe("alpha");
    expect(captureRef.current.endpoint.id).toBe("alpha");
    expect(storeMutations.some((m) => m.op === "active" && m.id === "ghost")).toBe(false);
  });

  it("probes against the freshly loaded list when the connection is only in storage", async () => {
    const { captureRef } = await mount();
    storeState.connections.push({ id: "gamma", name: "pi", ip: "100.0.0.3", port: 49200, token: "g", kind: "remote" });
    await act(async () => { await captureRef.current.setActive("gamma"); });
    expect(captureRef.current.activeId).toBe("gamma");
    await waitFor(() => expect(captureRef.current.probeState.get("gamma")).toBe("online"));
  });

  it("rename changes the alias in the store and the context, and touches no pool, token or active id", async () => {
    const { captureRef } = await mount();
    await act(async () => { await captureRef.current.rename("beta", "macbook-pro"); });
    expect(storeMutations).toContainEqual({ op: "rename", id: "beta", name: "macbook-pro" });
    expect(drops).toEqual([]);
    const beta = captureRef.current.connections.find((c) => c.id === "beta");
    expect(beta.name).toBe("macbook-pro");
    expect(beta.token).toBe("b");
    expect(captureRef.current.activeId).toBe("alpha");
  });

  it("addConnection hands the store the permission to move a saved address", async () => {
    const { captureRef } = await mount();
    const moved = { id: "beta", name: "macbook", url: "wss://moved.example.com", token: "b2", deviceId: "d", kind: "remote" };
    await act(async () => { await captureRef.current.addConnection(moved, { moveAddress: "beta" }); });
    expect(storeMutations.at(-1)).toMatchObject({ op: "save", options: { moveAddress: "beta" } });
    expect(captureRef.current.connections.find((c) => c.id === "beta").url).toBe("wss://moved.example.com");
  });

  it("forget drops only the targeted endpoint's pool", async () => {
    const { captureRef } = await mount();
    await act(async () => { await captureRef.current.forget("beta"); });
    expect(drops).toEqual(["beta"]);
    expect(captureRef.current.connections.find((c) => c.id === "beta")).toBeUndefined();
    expect(captureRef.current.activeId).toBe("alpha");
  });

  it("forgetting the active endpoint falls back to the next connection", async () => {
    const { captureRef } = await mount();
    await act(async () => { await captureRef.current.forget("alpha"); });
    expect(drops).toEqual(["alpha"]);
    expect(captureRef.current.activeId).toBe("beta");
    expect(captureRef.current.endpoint.id).toBe("beta");
  });

  it("unpair wipes all pools and clears the store", async () => {
    const { captureRef } = await mount();
    await act(async () => { await captureRef.current.unpair(); });
    expect(new Set(drops)).toEqual(new Set(["alpha", "beta"]));
    expect(storeMutations.some((m) => m.op === "clear")).toBe(true);
    expect(captureRef.current.connections).toHaveLength(0);
    expect(captureRef.current.endpoint).toBeNull();
    expect(clearImageCacheSpy).toHaveBeenCalled();
  });

  it("probeOne updates status + version for a single endpoint without touching others", async () => {
    const { captureRef } = await mount();
    probeResults.set("beta", { status: "offline", version: null });
    await act(async () => { await captureRef.current.probeOne("beta"); });
    expect(captureRef.current.probeState.get("beta")).toBe("offline");
    expect(captureRef.current.versionState.has("beta")).toBe(false);
    // alpha untouched.
    expect(captureRef.current.probeState.get("alpha")).toBe("online");
  });

  it("probeOne records the install kind and keeps it when a later probe cannot say", async () => {
    const { captureRef } = await mount();
    probeResults.set("beta", { status: "online", version: "0.9.4", installer: "docker", selfUpdate: false });
    await act(async () => { await captureRef.current.probeOne("beta"); });
    expect(captureRef.current.installState.get("beta")).toEqual({ installer: "docker", selfUpdate: false });

    probeResults.set("beta", { status: "offline", version: null });
    await act(async () => { await captureRef.current.probeOne("beta"); });
    expect(captureRef.current.installState.get("beta")).toEqual({ installer: "docker", selfUpdate: false });

    probeResults.set("beta", { status: "online", version: "0.9.5", installer: "uv", selfUpdate: true });
    await act(async () => { await captureRef.current.probeOne("beta"); });
    expect(captureRef.current.installState.get("beta")).toEqual({ installer: "uv", selfUpdate: true });
  });

  it("probeOne records update_available so the badge updates without a full reload", async () => {
    const { captureRef } = await mount();
    probeResults.set("beta", { status: "online", version: "0.9.4", updateAvailable: "0.9.5" });
    await act(async () => { await captureRef.current.probeOne("beta"); });
    expect(captureRef.current.updateState.get("beta")).toBe("0.9.5");
  });
});

describe("EndpointProvider call routing", () => {
  it("call() routes through the active endpoint", async () => {
    const { captureRef } = await mount();
    await act(async () => { await captureRef.current.call("host.profile.summaries", {}); });
    const args = callSpy.mock.calls[0];
    expect(args[0].id).toBe("alpha");
    expect(args[1]).toBe("host.profile.summaries");
  });

  it("call() rejects when there's no active endpoint", async () => {
    storeState = { v: 1, active_id: null, connections: [] };
    const { captureRef } = await mount();
    await expect(captureRef.current.call("host.profile.summaries", {})).rejects.toThrow(/No active/);
  });

  it("after setActive, subsequent call() routes through the NEW endpoint", async () => {
    const { captureRef } = await mount();
    await act(async () => { await captureRef.current.setActive("beta"); });
    callSpy.mockClear();
    await act(async () => { await captureRef.current.call("host.workgroups.list", {}); });
    expect(callSpy.mock.calls[0][0].id).toBe("beta");
  });
});


describe("EndpointProvider offline auto-reprobe", () => {
  it("re-probes the active endpoint while offline and recovers when it returns", async () => {
    const { captureRef } = await mount();
    vi.useFakeTimers();
    try {
      probeResults.set("alpha", { status: "offline", version: null });
      await act(async () => { await captureRef.current.probeOne("alpha"); });
      expect(captureRef.current.probeState.get("alpha")).toBe("offline");

      probeResults.set("alpha", { status: "online", version: "0.9.7" });
      await act(async () => {
        vi.advanceTimersByTime(4000);
        await Promise.resolve();
        await Promise.resolve();
      });
      expect(captureRef.current.probeState.get("alpha")).toBe("online");

      probeResults.set("alpha", { status: "offline", version: null });
      await act(async () => {
        vi.advanceTimersByTime(4000 * 2);
        await Promise.resolve();
        await Promise.resolve();
      });
      expect(captureRef.current.probeState.get("alpha")).toBe("online");
    } finally {
      vi.useRealTimers();
    }
  });
});

describe("EndpointProvider liveness", () => {
  it("re-probes the active daemon when a call fails on the transport, so a dropped daemon reads offline", async () => {
    const { captureRef } = await mount();
    await waitFor(() => expect(captureRef.current.probeState.get("alpha")).toBe("online"));
    probeResults.set("alpha", { status: "offline" });
    callSpy.mockRejectedValueOnce(Object.assign(new Error("connection closed before response"), { code: -32002, transport: true }));
    await act(async () => {
      await captureRef.current.call("host.profile.summaries", {}).catch(() => {});
    });
    await waitFor(() => expect(captureRef.current.probeState.get("alpha")).toBe("offline"));
  });

  it("leaves the status alone when the daemon answers with an error that shares a transport code", async () => {
    const { captureRef } = await mount();
    await waitFor(() => expect(captureRef.current.probeState.get("alpha")).toBe("online"));
    probeResults.set("alpha", { status: "offline" });
    callSpy.mockRejectedValueOnce(Object.assign(new Error("forbidden"), { code: -32001 }));
    await act(async () => {
      await captureRef.current.call("host.outputs.delete", {}).catch(() => {});
    });
    expect(captureRef.current.probeState.get("alpha")).toBe("online");
  });

  it("re-probes when a stream drops on the transport", async () => {
    const { captureRef } = await mount();
    await waitFor(() => expect(captureRef.current.probeState.get("alpha")).toBe("online"));
    probeResults.set("alpha", { status: "offline" });
    const onError = vi.fn();
    act(() => { captureRef.current.callStream("host.events.subscribe", {}, { onError }); });
    const handlers = callStreamSpy.mock.calls.at(-1)[3];
    act(() => handlers.onError(Object.assign(new Error("closed"), { code: -32002, transport: true })));
    expect(onError).toHaveBeenCalled();
    await waitFor(() => expect(captureRef.current.probeState.get("alpha")).toBe("offline"));
  });
});

describe("EndpointProvider · opening the connection sheet", () => {
  const identified = () => ({
    v: 1,
    active_id: "alpha",
    connections: [
      { id: "alpha", name: "umbrel", ip: "100.0.0.1", port: 49200, token: "a", kind: "remote", deviceId: "dev-a", connectionId: "conn-a", ownDeviceId: "own-a" },
      { id: "beta", name: "macbook", ip: "100.0.0.2", port: 49200, token: "b", kind: "remote", deviceId: "dev-b", connectionId: "conn-b", ownDeviceId: "own-b" },
    ],
  });
  const answersAsStored = () => {
    probeResults.set("alpha", { status: "online", version: "0.4.54", deviceId: "dev-a", connectionId: "conn-a", ownDeviceId: "own-a" });
    probeResults.set("beta", { status: "online", version: "0.4.54", deviceId: "dev-b", connectionId: "conn-b", ownDeviceId: "own-b" });
  };

  function Reader({ captureRef }) {
    captureRef.current = useEndpoint();
    useWorkgroups();
    return null;
  }

  async function mountReader() {
    _resetDaemonDataCache();
    const captureRef = { current: null };
    render(<EndpointProvider><Reader captureRef={captureRef} /></EndpointProvider>);
    await waitFor(() => expect(callSpy).toHaveBeenCalledTimes(1));
    await act(async () => {});
    return captureRef;
  }

  it("probing every connection refetches nothing and writes nothing when the daemons answer what is stored", async () => {
    storeState = identified();
    answersAsStored();
    const captureRef = await mountReader();
    const before = captureRef.current;
    storeMutations.length = 0;

    await act(async () => { await captureRef.current.probeAll(); });
    await act(async () => {});

    expect(callSpy).toHaveBeenCalledTimes(1);
    expect(storeMutations.filter((m) => m.op === "setDeviceIds" || m.op === "setIdentity")).toEqual([]);
    expect(captureRef.current.call).toBe(before.call);
    expect(captureRef.current.callStream).toBe(before.callStream);
    expect(captureRef.current.endpoint).toBe(before.endpoint);
    expect(captureRef.current.connections).toBe(before.connections);
  });

  it("a rename reaches endpoint.name and the rpc layer without changing call or refetching", async () => {
    storeState = identified();
    answersAsStored();
    const captureRef = await mountReader();
    const before = captureRef.current;

    await act(async () => { await captureRef.current.rename("alpha", "umbrel-home"); });
    await act(async () => {});

    expect(captureRef.current.endpoint.name).toBe("umbrel-home");
    expect(captureRef.current.call).toBe(before.call);
    expect(captureRef.current.callStream).toBe(before.callStream);
    expect(callSpy).toHaveBeenCalledTimes(1);
    await act(async () => { await captureRef.current.call("host.version", {}); });
    expect(callSpy.mock.calls.at(-1)[0].name).toBe("umbrel-home");
  });

  it("an identity a daemon reports for the first time is stored once and leaves the active endpoint alone", async () => {
    storeState = identified();
    delete storeState.connections[1].ownDeviceId;
    answersAsStored();
    const captureRef = await mountReader();
    const before = captureRef.current;
    storeMutations.length = 0;

    await act(async () => { await captureRef.current.probeAll(); });
    await act(async () => {});

    expect(storeMutations.filter((m) => m.op === "setDeviceIds")).toEqual([]);
    expect(storeMutations.filter((m) => m.op === "setIdentity")).toEqual([{ op: "setIdentity", count: 1 }]);
    expect(captureRef.current.connections.find((c) => c.id === "beta").ownDeviceId).toBe("own-b");
    expect(captureRef.current.endpoint).toBe(before.endpoint);
    expect(captureRef.current.call).toBe(before.call);
    expect(callSpy).toHaveBeenCalledTimes(1);
  });

  it("a changed token gives call a new identity", async () => {
    storeState = identified();
    answersAsStored();
    const captureRef = await mountReader();
    const before = captureRef.current;

    storeState.connections[0].token = "rotated";
    await act(async () => { await captureRef.current.probeAll(); });

    expect(captureRef.current.call).not.toBe(before.call);
  });
});

describe("EndpointProvider offline retries", () => {
  function Recorder({ seen }) {
    const ctx = useEndpoint();
    seen.push(ctx.probeState.get("alpha"));
    return null;
  }

  async function flush() {
    for (let i = 0; i < 6; i += 1) await Promise.resolve();
  }

  async function advance(ms) {
    await act(async () => {
      vi.advanceTimersByTime(ms);
      await flush();
    });
  }

  it("stays offline between retries and backs off 4, 8, 16 and 30 seconds", async () => {
    probeResults.set("alpha", { status: "offline", version: null });
    vi.useFakeTimers();
    const seen = [];
    try {
      render(<EndpointProvider><Recorder seen={seen} /></EndpointProvider>);
      await act(async () => { await flush(); });
      expect(seen.at(-1)).toBe("offline");
      const settledAt = seen.length - 1;
      const counts = [];
      for (const ms of [...OFFLINE_BACKOFF_MS, 30000]) {
        await advance(ms - 1);
        counts.push(probeCalls.length);
        await advance(1);
        counts.push(probeCalls.length);
      }
      expect(counts).toEqual([1, 2, 2, 3, 3, 4, 4, 5, 5, 6]);
      expect(seen.slice(settledAt).every((s) => s === "offline")).toBe(true);
    } finally {
      vi.useRealTimers();
    }
  });

  it("renders the consumers no more while a dead daemon keeps answering offline", async () => {
    probeResults.set("alpha", { status: "offline", version: null });
    vi.useFakeTimers();
    const seen = [];
    try {
      render(<EndpointProvider><Recorder seen={seen} /></EndpointProvider>);
      await act(async () => { await flush(); });
      await advance(OFFLINE_BACKOFF_MS[0]);
      const settled = seen.length;
      await advance(OFFLINE_BACKOFF_MS[1]);
      await advance(OFFLINE_BACKOFF_MS[2]);
      expect(probeCalls.length).toBeGreaterThanOrEqual(4);
      expect(seen.length).toBe(settled);
    } finally {
      vi.useRealTimers();
    }
  });

  it("catches a foreground state that changed before it subscribed", async () => {
    probeResults.set("alpha", { status: "offline", version: null });
    const original = AppState.currentState;
    AppState.currentState = "background";
    vi.useFakeTimers();
    try {
      render(<EndpointProvider><Recorder seen={[]} /></EndpointProvider>);
      AppState.currentState = "active";
      await act(async () => { await flush(); });
      const before = probeCalls.length;
      await advance(OFFLINE_BACKOFF_MS[0]);
      expect(probeCalls.length).toBe(before + 1);
    } finally {
      vi.useRealTimers();
      AppState.currentState = original;
    }
  });

  it("stops retrying while the app is in the background and probes again on return", async () => {
    probeResults.set("alpha", { status: "offline", version: null });
    const original = AppState.addEventListener;
    let onChange = null;
    AppState.addEventListener = (_event, fn) => {
      onChange = fn;
      return { remove: () => {} };
    };
    vi.useFakeTimers();
    try {
      render(<EndpointProvider><Recorder seen={[]} /></EndpointProvider>);
      await act(async () => { await flush(); });
      const before = probeCalls.length;
      await act(async () => { onChange("background"); await flush(); });
      await advance(120000);
      expect(probeCalls.length).toBe(before);
      await act(async () => { onChange("active"); await flush(); });
      expect(probeCalls.length).toBe(before + 1);
      await advance(OFFLINE_BACKOFF_MS[0]);
      expect(probeCalls.length).toBe(before + 2);
    } finally {
      vi.useRealTimers();
      AppState.addEventListener = original;
    }
  });
});

