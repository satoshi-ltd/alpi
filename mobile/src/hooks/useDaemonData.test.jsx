import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, act, waitFor } from "@testing-library/react";

vi.mock("../theme/ThemeContext", () => ({ useTheme: () => ({ colors: { accent: "#14110c" } }) }));

import { EndpointContext } from "../lib/EndpointContext";
import { _resetDaemonDataCache, expectSeed, FRESH_MS, useProfileMemory, useProfileSnapshot, useProfileSummaries } from "./useDaemonData";
import { _resetProfileEdits, applyEdits, beginEdit, confirmEdit } from "../lib/optimisticProfiles";

beforeEach(() => {
  _resetDaemonDataCache();
});

describe("useProfileSummaries and the default profile", () => {
  it("shows the default profile as the brand mark whatever shape it reports and never reads a fold", async () => {
    const call = vi.fn(async () => ({ profiles: [{ name: "default", is_default: true, shape: "round", accent: null }, { name: "doc", fold: "shield", accent: "#3899e2" }, { name: "lab", shape: "pill", accent: "#2cb3b5" }] }));
    const wrapper = ({ children }) => (
      <EndpointContext.Provider value={{ endpoint: { id: "old", name: "old" }, call }}>{children}</EndpointContext.Provider>
    );
    const { result } = renderHook(() => useProfileSummaries(), { wrapper });
    await waitFor(() => expect(result.current.data?.profiles).toHaveLength(3));
    const [alpi, doc, lab] = result.current.data.profiles;
    expect(alpi).toMatchObject({ shape: "twin", accent: "#14110c" });
    expect(doc).toMatchObject({ accent: "#3899e2" });
    expect(doc.shape).toBeUndefined();
    expect(lab).toMatchObject({ shape: "pill", accent: "#2cb3b5" });
  });

  it("returns the same data reference across renders while the snapshot is unchanged", async () => {
    const call = vi.fn(async () => ({ profiles: [{ name: "default", is_default: true }] }));
    const wrapper = ({ children }) => (
      <EndpointContext.Provider value={{ endpoint: { id: "stable", name: "stable" }, call }}>{children}</EndpointContext.Provider>
    );
    const { result, rerender } = renderHook(() => useProfileSummaries(), { wrapper });
    await waitFor(() => expect(result.current.data?.profiles).toHaveLength(1));
    const first = result.current.data;
    rerender();
    expect(result.current.data).toBe(first);
  });
});

describe("a landed read releases the confirmed choices it carries", () => {
  beforeEach(() => _resetProfileEdits());
  const mountOn = (hook, call) => {
    const wrapper = ({ children }) => (
      <EndpointContext.Provider value={{ endpoint: { id: "ep", name: "ep" }, call }}>{children}</EndpointContext.Provider>
    );
    return renderHook(hook, { wrapper });
  };

  it("a summaries read started after the confirmation shows the daemon's value", async () => {
    const ticket = beginEdit("ep", "doc", { shape: "heart" });
    confirmEdit(ticket);
    const call = vi.fn(async () => ({ profiles: [{ name: "doc", shape: "cloud", accent: "#3899e2" }] }));
    const { result } = mountOn(() => useProfileSummaries(), call);
    await waitFor(() => expect(result.current.data?.profiles?.[0]?.shape).toBe("cloud"));
  });

  it("a summaries read keeps a choice still pending", async () => {
    beginEdit("ep", "doc", { shape: "heart" });
    const call = vi.fn(async () => ({ profiles: [{ name: "doc", shape: "cloud", accent: "#3899e2" }] }));
    const { result } = mountOn(() => useProfileSummaries(), call);
    await waitFor(() => expect(result.current.data?.profiles).toHaveLength(1));
    expect(result.current.data.profiles[0].shape).toBe("heart");
  });

  it("a snapshot read releases the detail-only fields only", async () => {
    const tier = beginEdit("ep", "doc", { "tiers.fast.model": "m/a" });
    const shape = beginEdit("ep", "doc", { shape: "heart" });
    confirmEdit(tier);
    confirmEdit(shape);
    const call = vi.fn(async () => ({ detail: { name: "doc", shape: "cloud", tiers: { fast: { model: "m/z" } } } }));
    const { result } = mountOn(() => useProfileSnapshot("doc"), call);
    await waitFor(() => expect(result.current.data?.detail).toBeTruthy());
    const shown = applyEdits({ name: "doc", shape: "cloud", tiers: { fast: { model: "m/z" } } }, "ep");
    expect(shown.tiers.fast.model).toBe("m/z");
    expect(shown.shape).toBe("heart");
  });
});

describe("usePolledCall (via useProfileSummaries) endpoint switch", () => {
  it("clears snap synchronously when endpoint.id flips so the old endpoint's data does not bleed into the next render", async () => {
    const callsByEndpoint = {
      alpha: vi.fn(async () => ({ profiles: [{ name: "doc-alpha" }] })),
      beta: vi.fn(async () => ({ profiles: [{ name: "doc-beta" }] })),
    };
    function makeCall(ep) {
      return (method, params) => callsByEndpoint[ep.id](method, params);
    }

    const epAlpha = { id: "alpha", name: "alpha" };
    const epBeta = { id: "beta", name: "beta" };

    let currentEndpoint = epAlpha;
    let currentCall = makeCall(epAlpha);

    function Wrapper({ children }) {
      return (
        <EndpointContext.Provider value={{ endpoint: currentEndpoint, call: currentCall }}>
          {children}
        </EndpointContext.Provider>
      );
    }

    const { result, rerender } = renderHook(() => useProfileSummaries(), { wrapper: Wrapper });

    // Wait for alpha to populate.
    await waitFor(() =>
      expect(result.current.data?.profiles?.[0]?.name).toBe("doc-alpha"),
    );

    // Flip endpoint to beta (call also changes ref to point at beta).
    currentEndpoint = epBeta;
    currentCall = makeCall(epBeta);
    act(() => {
      rerender();
    });

    // CRITICAL: right after the endpoint flip — before beta's fetch resolves — snap must NOT still expose alpha's data.
    expect(result.current.data?.profiles?.[0]?.name).not.toBe("doc-alpha");
    expect(result.current.loading).toBe(true);

    // beta's data lands.
    await waitFor(() =>
      expect(result.current.data?.profiles?.[0]?.name).toBe("doc-beta"),
    );
  });

  it("a late-resolving inflight on the PREVIOUS endpoint does not clobber the current snap after a key flip", async () => {
    let resolveStale;
    const staleCall = vi.fn(
      () =>
        new Promise((resolve) => {
          resolveStale = resolve;
        }),
    );
    const freshCall = vi.fn(async () => ({ profiles: [{ name: "doc-fresh" }] }));
    const makeCall = (key) => (method, params) =>
      (key === "stale-ep" ? staleCall : freshCall)(method, params);

    let currentEndpoint = { id: "stale-ep" };
    let currentCall = makeCall("stale-ep");
    function Wrapper({ children }) {
      return (
        <EndpointContext.Provider value={{ endpoint: currentEndpoint, call: currentCall }}>
          {children}
        </EndpointContext.Provider>
      );
    }

    const { result, rerender } = renderHook(() => useProfileSummaries(), { wrapper: Wrapper });
    await waitFor(() => expect(staleCall).toHaveBeenCalledTimes(1));

    currentEndpoint = { id: "fresh-ep" };
    currentCall = makeCall("fresh-ep");
    act(() => rerender());
    await waitFor(() => expect(result.current.data?.profiles?.[0]?.name).toBe("doc-fresh"));

    // NOW resolve the stale promise — the captured-key listener guard must skip the setSnap call.
    await act(async () => {
      resolveStale({ profiles: [{ name: "STALE-doc" }] });
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(result.current.data?.profiles?.[0]?.name).toBe("doc-fresh");
  });
});

describe("useProfileSnapshot", () => {
  it("returns cached settings immediately while refreshing in the background", async () => {
    const call = vi.fn()
      .mockResolvedValueOnce({ detail: { name: "doc" }, usage: { days: [] } })
      .mockResolvedValue({ detail: { name: "doc", model: "openrouter/x" }, usage: { days: [] } });

    function Wrapper({ children }) {
      return (
        <EndpointContext.Provider value={{ endpoint: { id: "alpha" }, call }}>
          {children}
        </EndpointContext.Provider>
      );
    }

    const first = renderHook(() => useProfileSnapshot("doc"), { wrapper: Wrapper });
    await waitFor(() => expect(first.result.current.data?.detail?.name).toBe("doc"));
    first.unmount();

    const later = Date.now() + FRESH_MS + 1;
    const clock = vi.spyOn(Date, "now").mockReturnValue(later);
    try {
      const second = renderHook(() => useProfileSnapshot("doc"), { wrapper: Wrapper });
      expect(second.result.current.data?.detail?.name).toBe("doc");
      expect(second.result.current.loading).toBe(true);

      await act(async () => {
        await second.result.current.refresh();
      });

      expect(second.result.current.data?.detail?.model).toBe("openrouter/x");
    } finally {
      clock.mockRestore();
    }
  });

  it("a screen mounted over settings read under two seconds ago does not read them again", async () => {
    const call = vi.fn(async () => ({ detail: { name: "doc" }, usage: { days: [] } }));
    const Wrapper = ({ children }) => (
      <EndpointContext.Provider value={{ endpoint: { id: "alpha" }, call }}>{children}</EndpointContext.Provider>
    );
    const first = renderHook(() => useProfileSnapshot("doc"), { wrapper: Wrapper });
    await waitFor(() => expect(first.result.current.data?.detail?.name).toBe("doc"));
    first.unmount();

    const second = renderHook(() => useProfileSnapshot("doc"), { wrapper: Wrapper });
    await act(async () => {});
    expect(second.result.current.data?.detail?.name).toBe("doc");
    expect(second.result.current.loading).toBe(false);
    expect(call).toHaveBeenCalledTimes(1);
  });

  it("keeps cached settings on transient failure", async () => {
    const call = vi.fn()
      .mockResolvedValueOnce({ detail: { name: "doc" }, schedules: { jobs: [{ id: "daily" }] } })
      .mockRejectedValueOnce(new Error("network down"));

    function Wrapper({ children }) {
      return (
        <EndpointContext.Provider value={{ endpoint: { id: "remote" }, call }}>
          {children}
        </EndpointContext.Provider>
      );
    }

    const { result } = renderHook(() => useProfileSnapshot("doc"), { wrapper: Wrapper });
    await waitFor(() => expect(result.current.data?.schedules?.jobs?.[0]?.id).toBe("daily"));

    await act(async () => {
      await expect(result.current.refresh()).rejects.toThrow();
    });

    expect(result.current.data?.schedules?.jobs?.[0]?.id).toBe("daily");
    expect(result.current.error?.message).toBe("network down");
  });

  it("keeps cached settings on request timeout even though mobile timeouts use code -32000", async () => {
    const timeout = new Error("request timed out after 10000ms");
    timeout.code = -32000;
    const call = vi.fn()
      .mockResolvedValueOnce({ detail: { name: "doc" } })
      .mockRejectedValueOnce(timeout);

    function Wrapper({ children }) {
      return (
        <EndpointContext.Provider value={{ endpoint: { id: "slow" }, call }}>
          {children}
        </EndpointContext.Provider>
      );
    }

    const { result } = renderHook(() => useProfileSnapshot("doc"), { wrapper: Wrapper });
    await waitFor(() => expect(result.current.data?.detail?.name).toBe("doc"));

    await act(async () => {
      await expect(result.current.refresh()).rejects.toThrow();
    });

    expect(result.current.data?.detail?.name).toBe("doc");
    expect(result.current.error?.message).toContain("timed out");
  });


  it("drops cached settings on auth failure", async () => {
    const auth = new Error("auth-failed");
    auth.code = -32000;
    const call = vi.fn()
      .mockResolvedValueOnce({ detail: { name: "doc" } })
      .mockRejectedValueOnce(auth);

    function Wrapper({ children }) {
      return (
        <EndpointContext.Provider value={{ endpoint: { id: "secure" }, call }}>
          {children}
        </EndpointContext.Provider>
      );
    }

    const { result } = renderHook(() => useProfileSnapshot("doc"), { wrapper: Wrapper });
    await waitFor(() => expect(result.current.data?.detail?.name).toBe("doc"));

    await act(async () => {
      await expect(result.current.refresh()).rejects.toThrow();
    });

    expect(result.current.data).toBe(null);
    expect(result.current.error?.message).toBe("auth-failed");
  });

  it("keeps cached settings when the connection is disabled", async () => {
    const disabled = new Error("auth-failed");
    disabled.code = -32000;
    disabled.data = { reason: "connection-disabled" };
    const call = vi.fn()
      .mockResolvedValueOnce({ detail: { name: "doc" } })
      .mockRejectedValueOnce(disabled);

    function Wrapper({ children }) {
      return (
        <EndpointContext.Provider value={{ endpoint: { id: "paused" }, call }}>
          {children}
        </EndpointContext.Provider>
      );
    }

    const { result } = renderHook(() => useProfileSnapshot("doc"), { wrapper: Wrapper });
    await waitFor(() => expect(result.current.data?.detail?.name).toBe("doc"));

    await act(async () => {
      await expect(result.current.refresh()).rejects.toThrow();
    });

    expect(result.current.data?.detail?.name).toBe("doc");
    expect(result.current.error?.data?.reason).toBe("connection-disabled");
  });

  it("marks method-not-found as unsupported for section fallback", async () => {
    const err = new Error("method-not-found");
    err.code = -32601;
    const call = vi.fn().mockRejectedValue(err);

    function Wrapper({ children }) {
      return (
        <EndpointContext.Provider value={{ endpoint: { id: "old" }, call }}>
          {children}
        </EndpointContext.Provider>
      );
    }

    const { result } = renderHook(() => useProfileSnapshot("doc"), { wrapper: Wrapper });
    await waitFor(() => expect(result.current.unsupported).toBe(true));
  });
});

describe("useProfileSnapshot sections", () => {
  it("requests every section except storage so the snapshot never pays the os.walk", async () => {
    const call = vi.fn(async () => ({ detail: {} }));
    const endpoint = { id: "ep1", name: "ep1" };
    function Wrapper({ children }) {
      return (
        <EndpointContext.Provider value={{ endpoint, call }}>
          {children}
        </EndpointContext.Provider>
      );
    }
    renderHook(() => useProfileSnapshot("doc"), { wrapper: Wrapper });
    await waitFor(() => expect(call).toHaveBeenCalledWith("host.settings.profile_snapshot", {
      profile: "doc",
      sections: ["detail", "usage", "workgroups", "email", "schedules"],
    }));
  });
});

describe('seedCache + useSessionsList skipWhen', () => {
  it('seedCache pre-populates a key so a consumer paints synchronously without fetching', async () => {
    const { seedCache, useProfileSummaries } = await import('./useDaemonData');
    const payload = { profiles: [{ name: 'seeded' }] };
    seedCache('ep-seed', 'host.profile.summaries', {}, payload);
    const call = vi.fn(async () => ({ profiles: [{ name: 'fresh' }] }));
    const endpoint = { id: 'ep-seed', name: 'ep-seed' };
    function Wrapper({ children }) {
      return (
        <EndpointContext.Provider value={{ endpoint, call }}>{children}</EndpointContext.Provider>
      );
    }
    const clock = vi.spyOn(Date, 'now').mockReturnValue(Date.now() + FRESH_MS + 1);
    try {
      const { result } = renderHook(() => useProfileSummaries(), { wrapper: Wrapper });
      // Synchronous first paint from the seed, before any fetch resolves.
      expect(result.current.data).toEqual(payload);
      await waitFor(() => expect(result.current.data?.profiles?.[0]?.name).toBe('fresh'));
    } finally {
      clock.mockRestore();
    }
  });

  it('a list marked stale after a delete is read on the next visit although it was just read', async () => {
    const { seedCache, staleInbox, useProfileSummaries } = await import('./useDaemonData');
    seedCache('ep-stale', 'host.profile.summaries', {}, { profiles: [{ name: 'gone' }, { name: 'kept' }] });
    const call = vi.fn(async () => ({ profiles: [{ name: 'kept' }] }));
    const endpoint = { id: 'ep-stale', name: 'ep-stale' };
    function Wrapper({ children }) {
      return (
        <EndpointContext.Provider value={{ endpoint, call }}>{children}</EndpointContext.Provider>
      );
    }
    const first = renderHook(() => useProfileSummaries(), { wrapper: Wrapper });
    await act(async () => { await Promise.resolve(); });
    expect(call).not.toHaveBeenCalled();
    first.unmount();

    staleInbox('ep-stale');
    const second = renderHook(() => useProfileSummaries(), { wrapper: Wrapper });
    expect(second.result.current.data.profiles).toHaveLength(2);
    await waitFor(() => expect(second.result.current.data.profiles).toEqual([{ name: 'kept' }]));
  });

  it('useSessionsList with skipWhen:true issues no RPC', async () => {
    const { useSessionsList } = await import('./useDaemonData');
    const call = vi.fn(async () => ({ sessions: [] }));
    const endpoint = { id: 'ep1', name: 'ep1' };
    function Wrapper({ children }) {
      return (
        <EndpointContext.Provider value={{ endpoint, call }}>{children}</EndpointContext.Provider>
      );
    }
    renderHook(() => useSessionsList('doc', 30, { skipWhen: true }), { wrapper: Wrapper });
    await Promise.resolve();
    expect(call).not.toHaveBeenCalled();
  });
});

describe("useWorkgroupTasks", () => {
  const RUN = {
    active: { slug: "media-build", title: "rebuild", opened_seq: 43 },
    closed: [{ slug: "media-config", result: "skipped · no config change", closed_seq: 42, blocked: false }],
    blocked: null,
    pipeline_run: {
      pipeline: "media-update",
      status: "running",
      started_seq: 37,
      current_phase: "media-build",
      phases: [
        { slug: "media-update", state: "completed", seq: 40 },
        { slug: "media-config", state: "skipped", seq: 42 },
        { slug: "media-build", state: "current", seq: 43 },
        { slug: "media-qa", state: "pending", seq: null },
      ],
    },
  };

  function wrapperFor(call, endpoint = { id: "ep1" }) {
    return ({ children }) => (
      <EndpointContext.Provider value={{ endpoint, call }}>{children}</EndpointContext.Provider>
    );
  }

  it("asks the daemon for the canonical fold", async () => {
    const { useWorkgroupTasks } = await import("./useDaemonData");
    const call = vi.fn(async () => RUN);
    const { result } = renderHook(() => useWorkgroupTasks("mira", "wg1"), { wrapper: wrapperFor(call) });
    await waitFor(() => expect(result.current.data?.pipeline_run?.pipeline).toBe("media-update"));
    expect(call).toHaveBeenCalledWith("host.workgroup.tasks", { profile: "mira", wg_id: "wg1" });
    expect(result.current.data.pipeline_run.phases[1].state).toBe("skipped");
  });

  it("issues no RPC without a profile or a workgroup", async () => {
    const { useWorkgroupTasks } = await import("./useDaemonData");
    const call = vi.fn(async () => RUN);
    renderHook(() => useWorkgroupTasks(null, "wg1"), { wrapper: wrapperFor(call) });
    renderHook(() => useWorkgroupTasks("mira", null), { wrapper: wrapperFor(call) });
    await Promise.resolve();
    expect(call).not.toHaveBeenCalled();
  });

  it("refresh re-folds so an ad-hoc task drops the prior run", async () => {
    const { useWorkgroupTasks } = await import("./useDaemonData");
    const call = vi.fn()
      .mockResolvedValueOnce(RUN)
      .mockResolvedValueOnce({
        active: { slug: "hotfix", title: "patch", opened_seq: 60 },
        closed: [],
        blocked: null,
        pipeline_run: null,
      });
    const { result } = renderHook(() => useWorkgroupTasks("mira", "wg1"), { wrapper: wrapperFor(call) });
    await waitFor(() => expect(result.current.data?.pipeline_run).toBeTruthy());

    await act(async () => {
      await result.current.refresh();
    });

    expect(result.current.data.pipeline_run).toBe(null);
    expect(result.current.data.active.slug).toBe("hotfix");
  });
});

describe("useWorkgroups", () => {
  it("asks every list for the pipeline status once, on the call the roster and the workgroup screen share", async () => {
    const { useWorkgroups } = await import("./useDaemonData");
    const call = vi.fn(async () => ({ workgroups: [{ id: "wg1", pipeline_status: null }] }));
    const wrapper = ({ children }) => <EndpointContext.Provider value={{ endpoint: { id: "ep1" }, call }}>{children}</EndpointContext.Provider>;
    renderHook(() => [useWorkgroups(), useWorkgroups()], { wrapper });
    await waitFor(() => expect(call).toHaveBeenCalled());
    expect(call.mock.calls).toEqual([["host.workgroups.list", { include_pipeline_status: true }]]);
    renderHook(() => useWorkgroups("mira"), { wrapper });
    await waitFor(() => expect(call).toHaveBeenCalledWith("host.workgroups.list", { profile: "mira", include_pipeline_status: true }));
  });
});

describe("useProfileMemory", () => {
  it("exposes per-file usage alongside the raw text", async () => {
    const call = vi.fn(async (method) => {
      if (method === "host.profile.read_file") return { text: "body" };
      if (method === "host.profile.memory_usage") {
        return { files: { "AGENT.md": { used: 4000, limit: 8000, pct: 50, over: false } } };
      }
      return {};
    });
    const endpoint = { id: "e1", name: "e1" };
    function Wrapper({ children }) {
      return (
        <EndpointContext.Provider value={{ endpoint, call }}>{children}</EndpointContext.Provider>
      );
    }
    const { result } = renderHook(() => useProfileMemory("doc"), { wrapper: Wrapper });
    await waitFor(() => expect(result.current.usage).toBeTruthy());
    expect(result.current.usage["AGENT.md"].pct).toBe(50);
  });

  it("clears the previous scope synchronously so it never paints after a profile flip", async () => {
    const call = vi.fn(async (method, params) => {
      if (method === "host.profile.read_file") {
        return { text: params.rel_path.includes("AGENT") ? `body-${params.profile}` : "" };
      }
      return { files: {} };
    });
    const endpoint = { id: "e1" };
    const Wrapper = ({ children }) => (
      <EndpointContext.Provider value={{ endpoint, call }}>{children}</EndpointContext.Provider>
    );
    const { result, rerender } = renderHook(({ p }) => useProfileMemory(p), {
      wrapper: Wrapper,
      initialProps: { p: "alpha" },
    });
    await waitFor(() => expect(result.current.data?.["AGENT.md"]).toBe("body-alpha"));

    act(() => rerender({ p: "beta" }));
    expect(result.current.data).toBe(null);
    expect(result.current.loading).toBe(true);

    await waitFor(() => expect(result.current.data?.["AGENT.md"]).toBe("body-beta"));
  });

  it("drops a pending read when the endpoint disappears before it resolves", async () => {
    let resolveRead;
    const call = vi.fn((method) => {
      if (method === "host.profile.read_file") {
        return new Promise((r) => { resolveRead = () => r({ text: "late" }); });
      }
      return Promise.resolve({ files: {} });
    });
    let endpoint = { id: "e1" };
    const Wrapper = ({ children }) => (
      <EndpointContext.Provider value={{ endpoint, call }}>{children}</EndpointContext.Provider>
    );
    const { result, rerender } = renderHook(() => useProfileMemory("doc"), { wrapper: Wrapper });
    await waitFor(() => expect(call).toHaveBeenCalled());

    endpoint = null;
    act(() => rerender());
    expect(result.current.data).toBe(null);
    expect(result.current.loading).toBe(false);

    await act(async () => { resolveRead(); await Promise.resolve(); await Promise.resolve(); });
    expect(result.current.data).toBe(null);
  });
});

describe("usePolledCall error latch", () => {
  it("keeps the error up while a retry is in flight, so a warning never blinks off mid-poll", async () => {
    _resetDaemonDataCache();
    let failSecond;
    const call = vi
      .fn()
      .mockRejectedValueOnce(new Error("timeout"))
      .mockImplementationOnce(() => new Promise((_, rej) => { failSecond = () => rej(new Error("timeout")); }));
    const endpoint = { id: "latch-1", name: "casa" };
    const wrapper = ({ children }) => (
      <EndpointContext.Provider value={{ endpoint, call }}>{children}</EndpointContext.Provider>
    );
    const { result } = renderHook(() => useProfileSummaries(), { wrapper });

    await waitFor(() => expect(result.current.error).toBeTruthy());
    await act(async () => { result.current.refresh(); });
    expect(result.current.error).toBeTruthy();
    await act(async () => { failSecond(); await Promise.resolve(); });
    expect(result.current.error).toBeTruthy();
  });

  it("clears the error only when a read finally succeeds", async () => {
    _resetDaemonDataCache();
    const call = vi
      .fn()
      .mockRejectedValueOnce(new Error("timeout"))
      .mockResolvedValue({ profiles: [] });
    const endpoint = { id: "latch-2", name: "casa" };
    const wrapper = ({ children }) => (
      <EndpointContext.Provider value={{ endpoint, call }}>{children}</EndpointContext.Provider>
    );
    const { result } = renderHook(() => useProfileSummaries(), { wrapper });

    await waitFor(() => expect(result.current.error).toBeTruthy());
    await act(async () => { await result.current.refresh().catch(() => {}); });
    await waitFor(() => expect(result.current.error).toBeNull());
  });
});


describe("refresh over data that is already on screen", () => {
  it("rejects with the failure and keeps the stale data", async () => {
    const call = vi.fn()
      .mockResolvedValueOnce({ profiles: [{ name: "doc" }] })
      .mockRejectedValueOnce(new Error("offline"));
    const endpoint = { id: "stale-1" };
    const wrapper = ({ children }) => (
      <EndpointContext.Provider value={{ endpoint, call }}>{children}</EndpointContext.Provider>
    );
    const { result } = renderHook(() => useProfileSummaries(), { wrapper });
    await waitFor(() => expect(result.current.data?.profiles?.[0]?.name).toBe("doc"));

    let outcome;
    await act(async () => { outcome = result.current.refresh(); await outcome.catch(() => {}); });

    await expect(outcome).rejects.toThrow("offline");
    expect(result.current.data?.profiles?.[0]?.name).toBe("doc");
  });

  it("resolves with the fresh data when the call succeeds", async () => {
    const call = vi.fn()
      .mockResolvedValueOnce({ profiles: [{ name: "doc" }] })
      .mockResolvedValueOnce({ profiles: [{ name: "doc2" }] });
    const endpoint = { id: "stale-2" };
    const wrapper = ({ children }) => (
      <EndpointContext.Provider value={{ endpoint, call }}>{children}</EndpointContext.Provider>
    );
    const { result } = renderHook(() => useProfileSummaries(), { wrapper });
    await waitFor(() => expect(result.current.data?.profiles?.[0]?.name).toBe("doc"));

    let fresh;
    await act(async () => { fresh = await result.current.refresh(); });

    expect(fresh.profiles[0].name).toBe("doc2");
  });
});

describe("a probe answer older than the data on screen", () => {
  it("does not replace a read that landed after the probe was sent, nor mark it fresh", async () => {
    let now = 1_000_000;
    const clock = vi.spyOn(Date, "now").mockImplementation(() => now);
    try {
      const call = vi.fn(async () => ({ profiles: [{ name: "first" }] }));
      const wrapper = ({ children }) => (
        <EndpointContext.Provider value={{ endpoint: { id: "ep-late", name: "ep-late" }, call }}>{children}</EndpointContext.Provider>
      );
      const { result } = renderHook(() => useProfileSummaries(), { wrapper });
      await waitFor(() => expect(result.current.data?.profiles?.[0]?.name).toBe("first"));

      now += 10_000;
      const probe = expectSeed("ep-late", "host.profile.summaries", {});
      now += 100;
      call.mockResolvedValue({ profiles: [{ name: "newer" }] });
      await act(async () => { await result.current.invalidate(); });
      const landedAt = result.current.updatedAt;

      now += 100;
      act(() => { probe.seed({ profiles: [{ name: "from the probe" }] }); probe.done(); });

      expect(result.current.data.profiles[0].name).toBe("newer");
      expect(result.current.updatedAt).toBe(landedAt);
    } finally {
      clock.mockRestore();
    }
  });

  it("still lands when nothing was read since the probe was sent", async () => {
    const probe = expectSeed("ep-seeded", "host.profile.summaries", {});
    probe.seed({ profiles: [{ name: "from the probe" }] });
    probe.done();
    const call = vi.fn(async () => ({ profiles: [{ name: "read" }] }));
    const wrapper = ({ children }) => (
      <EndpointContext.Provider value={{ endpoint: { id: "ep-seeded", name: "ep-seeded" }, call }}>{children}</EndpointContext.Provider>
    );
    const { result } = renderHook(() => useProfileSummaries(), { wrapper });
    await act(async () => {});
    expect(result.current.data.profiles[0].name).toBe("from the probe");
    expect(call).not.toHaveBeenCalled();
  });
});
