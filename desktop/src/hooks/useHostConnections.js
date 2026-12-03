import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { defaultAsTwin } from "../lib/brandMark.js";
import { RATE_LIMITED, RATE_LIMITED_RETRY_MS } from "../lib/connection-status.js";
import { stampLastActive } from "../lib/connection-recency.js";
import { invoke } from "@tauri-apps/api/core";

import { pruneCachedMessages } from "../lib/workgroup-cache.js";
import { subscribe } from "../lib/daemon-bus.js";
import { purgeConnectionStorage } from "../lib/connection-gc.js";
import { invalidateConnectionCaches } from "../lib/swr-cache.js";
import {
  invalidateTranscriptCache,
  invalidateWorkgroupTranscriptCache,
} from "../lib/workgroup-fetch.js";
import { invalidateSessionCache } from "../lib/session-cache.js";
import { invalidateProfileDetailCache } from "./useProfileDetail.js";
import { announceActiveConnection } from "./useActiveRole.js";
import { purgeConnectionReadState } from "./useReadState.js";
import { LANDING_VIEW } from "../lib/landing.js";
import { keepUnchanged } from "../lib/stableList.js";
import {
  applyEditsToRows,
  editClock,
  releaseLanded,
  useProfileEdits,
} from "../lib/optimisticProfiles.js";
import { toastFailed } from "../../../common/toastSpec.mjs";

const PROFILES_CACHE_PREFIX = "alf:profiles:v1:";
const WORKGROUPS_CACHE_PREFIX = "alf:workgroups:v1:";
const TRANSIENT_CACHE_PREFIXES = [
  "alpi.session.cache.v1.",
  "alpi.workgroup.cache.",
  "alpi:workgroup-task-cache:",
];
export const RELOAD_RETRY_MS = [1500, 5000, 15000, 30000, 60000];
const ROSTER_POLL_MS = 60000;
const OFFLINE_REPROBE_MIN_MS = 4000;
const OFFLINE_REPROBE_MAX_MS = 60000;

function parsePairingPayload(payload) {
  const text = payload.trim();
  if (text.startsWith("alpi://device?")) {
    const url = new URL(text.replace(/\s+/g, ""));
    const endpointUrl = url.searchParams.get("url");
    const legacyHost = url.searchParams.get("host");
    const legacyPort = Number(url.searchParams.get("port"));
    return {
      url: endpointUrl || (legacyHost && legacyPort ? `ws://${legacyHost}:${legacyPort}` : ""),
      name: url.searchParams.get("name"),
      token: url.searchParams.get("token"),
      pairingToken: url.searchParams.get("pairing_token"),
    };
  }
  const parsed = JSON.parse(text);
  const endpointUrl = parsed.u ?? parsed.url;
  const legacyHost = parsed.i ?? parsed.ip;
  const legacyPort = Number(parsed.p ?? parsed.port);
  return {
    url: endpointUrl || (legacyHost && legacyPort ? `ws://${legacyHost}:${legacyPort}` : ""),
    name: parsed.n ?? parsed.name,
    token: parsed.t ?? parsed.token,
    pairingToken: parsed.g ?? parsed.pairing_token,
  };
}

export function useHostConnections({
  setSessionData,
  clearTurnsForConnection,
  setRewriteDraft,
  setActiveTask,
  setView,
  notify,
}) {
  const [hostConnections, setHostConnections] = useState({
    active_id: "local",
    connections: [],
  });
  const [profiles, setProfiles] = useState([]);
  const [workgroups, setWorkgroups] = useState([]);
  const [connectionSyncing, setConnectionSyncing] = useState(false);
  const [rosterStale, setRosterStale] = useState(true);
  const [rosterAnsweredId, setRosterAnsweredId] = useState(null);
  const [rosterSettledId, setRosterSettledId] = useState(null);
  const [rosterGeneration, setRosterGeneration] = useState(0);
  const [switchTargetId, setSwitchTargetId] = useState(null);
  useEffect(() => {
    if (!connectionSyncing) setSwitchTargetId(null);
  }, [connectionSyncing]);

  const hostConnectionsRef = useRef(hostConnections);
  const connectionSwitchRef = useRef(0);
  const syncedStatusRef = useRef("");
  const reloadAttemptRef = useRef(0);
  const reloadGenerationRef = useRef(0);
  const reloadInFlightRef = useRef(null);
  const reloadRetryRef = useRef(null);
  useEffect(() => () => {
    clearTimeout(reloadRetryRef.current);
    reloadGenerationRef.current += 1;
    reloadInFlightRef.current = null;
  }, []);

  const reloadConnections = useCallback(async ({ acceptActiveChange = false } = {}) => {
    const switchId = connectionSwitchRef.current;
    const expectedActiveId = hostConnectionsRef.current?.active_id ?? "local";
    try {
      const value = await invoke("host_connections");
      if (connectionSwitchRef.current !== switchId) return null;
      const current = hostConnectionsRef.current;
      if (
        !acceptActiveChange &&
        current?.connections?.length > 0 &&
        value?.active_id !== expectedActiveId
      ) {
        return null;
      }
      hostConnectionsRef.current = value;
      setHostConnections(value);
      announceActiveConnection(value);
      return value;
    } catch {
      return null;
    }
  }, []);

  // Local mtime patch for background workgroup activity — keeps the sidebar's recency order and time truthful without a per-post workgroups RPC. Capped at one patch per second per workgroup.
  const touchWorkgroup = useCallback((profile, wgId) => {
    const now = Math.floor(Date.now() / 1000);
    setWorkgroups((rows) => {
      let changed = false;
      const next = rows.map((w) => {
        if (w.id !== wgId || w.profile !== profile) return w;
        if ((w.mtime ?? 0) >= now) return w;
        changed = true;
        return { ...w, mtime: now };
      });
      return changed ? next : rows;
    });
  }, []);

  const applyProfilesAndWorkgroups = useCallback((ps, ws) => {
    setProfiles((prev) => keepUnchanged(prev, ps));
    setWorkgroups(ws);
    pruneCachedMessages(hostConnectionsRef.current?.active_id, ws);
  }, []);

  const clearConnectionContent = useCallback(() => {
    applyProfilesAndWorkgroups([], []);
    setSessionData(null);
    clearTurnsForConnection(hostConnectionsRef.current?.active_id ?? null);
    setRewriteDraft(null);
    setActiveTask(null);
    setView((v) => (v.kind === "settings" ? v : LANDING_VIEW));
  }, [
    applyProfilesAndWorkgroups,
    setSessionData,
    clearTurnsForConnection,
    setRewriteDraft,
    setActiveTask,
    setView,
  ]);

  const loadFromCache = useCallback(
    (connectionId = null) => {
      const activeId =
        connectionId ?? hostConnectionsRef.current?.active_id ?? "local";
      setRosterStale(true);
      try {
        const cachedPs = JSON.parse(
          localStorage.getItem(`${PROFILES_CACHE_PREFIX}${activeId}`) ?? "[]",
        );
        const cachedWs = JSON.parse(
          localStorage.getItem(`${WORKGROUPS_CACHE_PREFIX}${activeId}`) ?? "[]",
        );
        const ps = Array.isArray(cachedPs) ? cachedPs.map(defaultAsTwin("var(--accent)")) : [];
        const ws = Array.isArray(cachedWs) ? cachedWs : [];
        applyProfilesAndWorkgroups(ps, ws);
      } catch {}
    },
    [applyProfilesAndWorkgroups],
  );

  const saveToCache = useCallback((connectionId, ps, ws) => {
    const profilesKey = `${PROFILES_CACHE_PREFIX}${connectionId}`;
    const workgroupsKey = `${WORKGROUPS_CACHE_PREFIX}${connectionId}`;
    const serializedProfiles = JSON.stringify(ps);
    const serializedWorkgroups = JSON.stringify(ws);
    const write = () => {
      if (ps !== undefined) localStorage.setItem(profilesKey, serializedProfiles);
      if (ws !== undefined) localStorage.setItem(workgroupsKey, serializedWorkgroups);
    };
    try {
      write();
      return;
    } catch (error) {
      if (error?.name !== "QuotaExceededError") return;
    }
    try {
      const known = new Set((hostConnectionsRef.current?.connections ?? []).map((c) => c.id));
      const staleRoster = (key) => {
        const prefix = [PROFILES_CACHE_PREFIX, WORKGROUPS_CACHE_PREFIX].find((p) => key.startsWith(p));
        return prefix ? !known.has(key.slice(prefix.length)) : key === "alf:profiles:v1" || key === "alf:workgroups:v1";
      };
      const disposable = [];
      for (let i = 0; i < localStorage.length; i += 1) {
        const key = localStorage.key(i);
        if (key && (TRANSIENT_CACHE_PREFIXES.some((prefix) => key.startsWith(prefix)) || staleRoster(key))) {
          disposable.push(key);
        }
      }
      for (const key of disposable) localStorage.removeItem(key);
      write();
    } catch {}
  }, []);

  const dropWorkgroup = useCallback((connectionId, profile, wgId) => {
    const targetId = connectionId || "local";
    if (hostConnectionsRef.current?.active_id !== targetId) return;
    invalidateWorkgroupTranscriptCache(targetId, profile, wgId);
    setWorkgroups((rows) => {
      const next = rows.filter((w) => w.profile !== profile || w.id !== wgId);
      if (next.length === rows.length) return rows;
      saveToCache(targetId, profiles, next);
      pruneCachedMessages(targetId, next);
      return next;
    });
  }, [profiles, saveToCache]);

  const showCachedOrClear = useCallback(
    (connectionId, status) => {
      if (status === "auth-failed") {
        clearConnectionContent();
      } else {
        loadFromCache(connectionId);
      }
    },
    [clearConnectionContent, loadFromCache],
  );

  const reload = useCallback(({ trailing = true } = {}) => {
    const cur = hostConnectionsRef.current;
    const activeId = cur?.active_id ?? "local";
    const switchId = connectionSwitchRef.current;
    const active = cur?.connections?.find((c) => c.id === activeId);
    const pending = reloadInFlightRef.current;
    if (active?.status === "online" && pending?.activeId === activeId && pending.switchId === switchId) {
      pending.dirty ||= trailing;
      return pending.promise;
    }
    const request = { activeId, switchId, dirty: false, promise: null };
    reloadInFlightRef.current = request;
    request.promise = (async () => {
      const requestId = ++reloadGenerationRef.current;
      clearTimeout(reloadRetryRef.current);
      if (active?.status !== "online") {
        showCachedOrClear(activeId, active?.status);
        setRosterStale(true);
        setConnectionSyncing(false);
        reloadConnections();
        return;
      }
      setConnectionSyncing(true);
      const stillCurrent = () =>
        reloadGenerationRef.current === requestId &&
        hostConnectionsRef.current?.active_id === activeId &&
        connectionSwitchRef.current === switchId;
      const canApply = () => stillCurrent() &&
        hostConnectionsRef.current?.connections?.find((c) => c.id === activeId)?.status === "online";
      const results = await Promise.allSettled([
        (async () => {
          const since = editClock();
          let ps = await invoke("profile_summaries", { connectionId: activeId });
          if (activeId === "local" && Array.isArray(ps) && ps.length === 0) {
            const fallback = await invoke("profiles");
            if (Array.isArray(fallback) && fallback.length > 0) ps = fallback;
          }
          if (!canApply()) return;
          if (Array.isArray(ps)) ps = ps.map(defaultAsTwin("var(--accent)"));
          setProfiles((prev) => keepUnchanged(prev, ps));
          saveToCache(activeId, ps, undefined);
          releaseLanded(activeId, since, ps);
          return true;
        })().catch((error) => {
          if (canApply()) setRosterStale(true);
          throw error;
        }),
        (async () => {
          const ws = await invoke("workgroups", { profile: null, connectionId: activeId });
          if (!canApply()) return;
          setWorkgroups(ws);
          saveToCache(activeId, undefined, ws);
          pruneCachedMessages(activeId, ws);
          return true;
        })().catch((error) => {
          if (canApply()) setRosterStale(true);
          throw error;
        }),
      ]);
      if (!stillCurrent()) return;
      const complete = canApply() && results.every((r) => r.status === "fulfilled" && r.value === true);
      setRosterStale(!complete);
      if (complete) {
        reloadAttemptRef.current = 0;
        setRosterAnsweredId(activeId);
        setRosterGeneration((n) => n + 1);
      } else if (canApply()) {
        const delay = RELOAD_RETRY_MS[Math.min(reloadAttemptRef.current, RELOAD_RETRY_MS.length - 1)];
        reloadAttemptRef.current += 1;
        reloadRetryRef.current = setTimeout(() => {
          if (stillCurrent()) reloadRef.current();
        }, delay);
      }
      setConnectionSyncing(false);
      setRosterSettledId(activeId);
      reloadConnections();
    })().finally(() => {
      if (reloadInFlightRef.current !== request) return;
      reloadInFlightRef.current = null;
      if (request.dirty) reloadRef.current();
    });
    return request.promise;
  }, [reloadConnections, saveToCache, showCachedOrClear]);
  const reloadRef = useRef(reload);
  reloadRef.current = reload;

  useEffect(() => {
    return subscribe("connection-status", (event) => {
      const { id, status, error, alpi_version, update_available, installer, self_update, role } = event.payload ?? {};
      if (!id || !status) return;
      setHostConnections((prev) => {
        const before = prev.connections.find((c) => c.id === id);
        // A null role means "unchanged" (offline/status-only events don't re-probe the role) — never let it clear a role we already know.
        const nextRole = role ?? before?.role ?? null;
        if (
          before &&
          before.status === status &&
          before.error === error &&
          before.alpi_version === (alpi_version ?? null) &&
          before.update_available === (update_available ?? null) &&
          (before.installer ?? null) === (installer ?? null) &&
          (before.self_update ?? null) === (self_update ?? null) &&
          (before.role ?? null) === nextRole
        ) {
          return prev;
        }
        const next = {
          ...prev,
          connections: prev.connections.map((c) =>
            c.id === id
              ? {
                  ...c,
                  status,
                  error: error ?? null,
                  alpi_version: alpi_version ?? null,
                  update_available: update_available ?? null,
                  installer: installer ?? null,
                  self_update: self_update ?? null,
                  role: role ?? c.role ?? null,
                }
              : c,
          ),
        };
        hostConnectionsRef.current = next;
        return next;
      });
    });
  }, []);

  const activeConnectionForSync = hostConnections.connections.find(
    (c) => c.id === hostConnections.active_id,
  );
  // Status only (no error): the error string flapping during a restart must not re-fire reload/reprobe effects.
  const activeStatusKey = `${hostConnections.active_id}:${activeConnectionForSync?.status ?? "unknown"}`;

  useEffect(() => {
    const active = hostConnectionsRef.current.connections.find(
      (c) => c.id === hostConnectionsRef.current.active_id,
    );
    const status = active?.status;
    if (syncedStatusRef.current === activeStatusKey) return;
    syncedStatusRef.current = activeStatusKey;
    if (!active) return;
    if (status === "online") {
      reloadConnections().finally(() => reload({ trailing: false }));
    } else if (status === "auth-failed") {
      setConnectionSyncing(false);
      reloadConnections().finally(() => clearConnectionContent());
    } else if (status === "offline" || status === "disabled" || status === RATE_LIMITED) {
      setConnectionSyncing(false);
      reloadConnections().finally(() => loadFromCache(hostConnectionsRef.current.active_id));
    } else {
      loadFromCache(hostConnectionsRef.current.active_id);
    }
  }, [activeStatusKey, clearConnectionContent, loadFromCache, reload, reloadConnections]);

  // The backend owns active_id; painting any cache before asking it shows the local daemon's profiles under a remote connection's name on cold start. An online answer is fetched once, by the status effect.
  useEffect(() => {
    reloadConnections({ acceptActiveChange: true }).then((value) => {
      if (value === null) {
        reload();
        return;
      }
      const active = value.connections?.find((c) => c.id === value.active_id);
      showCachedOrClear(value.active_id, active?.status);
    });
    invoke("host_connections_probe_active").catch(() => {});
  }, [reload, reloadConnections, showCachedOrClear]);

  useEffect(() => {
    if (activeConnectionForSync?.status !== "online") return undefined;
    const timer = setInterval(() => {
      if (document.visibilityState !== "hidden") reloadRef.current();
    }, ROSTER_POLL_MS);
    return () => clearInterval(timer);
  }, [activeStatusKey]);

  // Offline has no liveness stream to recover on; terminal authentication states wait for user or host action. A rate-limited source re-probes once a minute: sooner only extends the daemon's window.
  useEffect(() => {
    const status = activeConnectionForSync?.status;
    const rateLimited = status === RATE_LIMITED;
    if (!rateLimited && status !== "offline" && status !== "unknown") return undefined;
    // Backoff resets to 4s each offline period — the effect re-runs on status change, bounding the recursion to one continuous outage.
    let delay = rateLimited ? RATE_LIMITED_RETRY_MS : OFFLINE_REPROBE_MIN_MS;
    let timer = null;
    const jitter = (ms) => (rateLimited ? ms : ms * (0.8 + Math.random() * 0.4));
    const tick = () => {
      invoke("host_connections_probe_active").catch(() => {});
      if (!rateLimited) delay = Math.min(delay * 2, OFFLINE_REPROBE_MAX_MS);
      timer = setTimeout(tick, jitter(delay));
    };
    timer = setTimeout(tick, jitter(delay));
    return () => { if (timer) clearTimeout(timer); };
  }, [activeStatusKey]); // eslint-disable-line react-hooks/exhaustive-deps

  // Probe runs fire-and-forget; awaiting it locks the UI for 8-16s on slow remotes.
  const onSetHostConnection = useCallback(
    (id) => {
      const current = hostConnectionsRef.current;
      if (current.active_id === id) return;
      stampLastActive(id);
      clearTimeout(reloadRetryRef.current);
      reloadAttemptRef.current = 0;
      const previousState = current;
      const switchId = ++connectionSwitchRef.current;
      // ref + state must flip BEFORE loadFromCache — pruneCachedMessages reads hostConnectionsRef
      const next = {
        ...previousState,
        active_id: id,
        connections: previousState.connections.map((c) =>
          c.id === id ? { ...c, status: "probing", error: null } : c,
        ),
      };
      hostConnectionsRef.current = next;
      setHostConnections(next);
      announceActiveConnection(next);
      setRewriteDraft(null);
      setSessionData(null);
      setActiveTask(null);
      setView((v) => (v.kind === "settings" ? v : LANDING_VIEW));
      setRosterAnsweredId(null);
      setRosterSettledId(null);
      loadFromCache(id);
      setSwitchTargetId(id);
      setConnectionSyncing(true);

      invoke("host_connection_set_active", { id })
        .then(() => {
          if (connectionSwitchRef.current !== switchId) return;
          invoke("host_connection_probe", { id })
            .then((status) => {
              if (connectionSwitchRef.current !== switchId) return;
              if (status === "online") {
                reloadConnections().finally(() => reload({ trailing: false }));
              } else if (status === "offline" || status === "disabled" || status === "auth-failed" || status === RATE_LIMITED) {
                setConnectionSyncing(false);
              }
            })
            .catch(() => {
              if (connectionSwitchRef.current === switchId) setConnectionSyncing(false);
            });
        })
        .catch((e) => {
          if (connectionSwitchRef.current === switchId) {
            hostConnectionsRef.current = previousState;
            setHostConnections(previousState);
            announceActiveConnection(previousState);
            loadFromCache(previousState.active_id);
            setView((v) => (v.kind === "settings" ? v : LANDING_VIEW));
            setConnectionSyncing(false);
            notify?.(String(e).includes("revoked")
        ? { title: "This device’s pairing was revoked", hint: "Pair it again to reconnect", kind: "danger" }
        : toastFailed("Couldn’t switch the connection", e));
          }
          reloadConnections();
        });
    },
    [
      loadFromCache,
      reload,
      reloadConnections,
      setRewriteDraft,
      setSessionData,
      setActiveTask,
      setView,
    ],
  );

  const onAddHostConnection = useCallback(
    async (payload) => {
      const { url, name, token, pairingToken } = parsePairingPayload(payload);
      if (!url || (!token && !pairingToken)) {
        throw new Error("pairing payload needs a URL and pairing credential");
      }
      const resolvedName = name ?? new URL(url).hostname;
      await invoke("host_connection_add_remote", {
        name: resolvedName,
        url,
        ...(token ? { token } : {}),
        ...(pairingToken ? { pairingToken } : {}),
      });
      await reloadConnections({ acceptActiveChange: true });
      invoke("host_connections_probe_active").catch(() => {});
      return { name: resolvedName };
    },
    [reloadConnections],
  );

  const onForgetHostConnection = useCallback(
    async (id) => {
      await invoke("host_connection_forget", { id });
      purgeConnectionStorage(id);
      purgeConnectionReadState(id);
      invalidateConnectionCaches(id);
      invalidateProfileDetailCache(id);
      invalidateTranscriptCache(id);
      invalidateSessionCache(id);
      try {
        await reloadConnections({ acceptActiveChange: true });
        await reload();
      } catch {}
    },
    [reload, reloadConnections],
  );

  const onRenameHostConnection = useCallback(
    async (id, name) => {
      await invoke("host_connection_rename", { id, name });
      await reloadConnections({ acceptActiveChange: false });
    },
    [reloadConnections],
  );

  const onRefreshHostConnectionStatus = useCallback(async () => {
    await invoke("host_connections_probe_all");
  }, []);

  const onLocalDaemonStarted = useCallback(async () => {
    await invoke("host_connections_probe_active").catch(() => {});
    await reloadConnections();
    await reload();
  }, [reloadConnections, reload]);

  const editsVersion = useProfileEdits();
  const shownProfiles = useMemo(
    () => applyEditsToRows(profiles, hostConnections.active_id),
    [profiles, hostConnections.active_id, editsVersion],
  );

  return {
    hostConnections,
    hostConnectionsRef,
    profiles: shownProfiles,
    setProfiles,
    workgroups,
    dropWorkgroup,
    connectionSyncing,
    rosterStale,
    connectionSwitching: switchTargetId != null && connectionSyncing,
    rosterAnswered: rosterAnsweredId != null && rosterAnsweredId === hostConnections.active_id,
    rosterSettled: rosterSettledId != null && rosterSettledId === hostConnections.active_id,
    rosterGeneration,
    onLocalDaemonStarted,
    touchWorkgroup,
    reload,
    onSetHostConnection,
    onAddHostConnection,
    onForgetHostConnection,
    onRenameHostConnection,
    onRefreshHostConnectionStatus,
  };
}
