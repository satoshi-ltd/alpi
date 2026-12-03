import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, renderHook } from "@testing-library/react";

const h = vi.hoisted(() => ({ listeners: [], notify: vi.fn() }));

vi.mock("../lib/daemon-bus.js", () => ({ subscribeDaemonEvent: (fn) => {
  h.listeners.push(fn);
  return () => { h.listeners = h.listeners.filter((x) => x !== fn); };
} }));
vi.mock("../primitives/Notification.jsx", () => ({ useNotify: () => h.notify }));

import { useScheduleToast } from "./useScheduleToast.js";

const failed = (extra = {}) => ({
  payload: {
    connection_id: "c1",
    frame: { event: "schedule.failed", data: { profile: "doc", job_id: "j1", title: "Morning brief", body: "provider timed out" } },
    ...extra,
  },
});

afterEach(() => {
  cleanup();
  h.notify.mockReset();
  h.listeners = [];
});

describe("useScheduleToast", () => {
  it("raises a danger toast about the profile for a live failure on the active connection, since the native banner stays quiet then", () => {
    renderHook(() => useScheduleToast("c1"));
    h.listeners.forEach((fn) => fn(failed()));
    expect(h.notify).toHaveBeenCalledWith({ title: "Morning brief failed", hint: "provider timed out", kind: "danger", subject: "doc" });
  });

  it("leaves a replayed failure to the native banner", () => {
    renderHook(() => useScheduleToast("c1"));
    h.listeners.forEach((fn) => fn(failed({ replay: true })));
    expect(h.notify).not.toHaveBeenCalled();
  });

  it("ignores a failure from another connection", () => {
    renderHook(() => useScheduleToast("c1"));
    h.listeners.forEach((fn) => fn(failed({ connection_id: "c2" })));
    expect(h.notify).not.toHaveBeenCalled();
  });

  it("raises nothing for other schedule events", () => {
    renderHook(() => useScheduleToast("c1"));
    h.listeners.forEach((fn) => fn({ payload: { connection_id: "c1", frame: { event: "schedule.done", data: { job_id: "j1" } } } }));
    expect(h.notify).not.toHaveBeenCalled();
  });
});
