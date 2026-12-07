import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { AppState } from 'react-native';

import { EndpointContext } from './EndpointContext';
import { clearImageCache } from '../hooks/useCachedImage';
import { expectSeed } from '../hooks/useDaemonData';
import { probe, probeAll } from './probe';
import { call as rpcCall, callStream as rpcCallStream, dropEndpointPool } from './rpc';
import { clearAll, loadConnections, removeConnection, renameConnection, rolesFromConnections, saveConnection, setActiveConnection, setDeviceIds, setIdentity, setRoles } from './store';
import { RATE_LIMITED_REPROBE_MS, RATE_LIMITED_STATUS } from './rateLimit';
import { endpointHost } from './endpoint';

export const OFFLINE_BACKOFF_MS = [4000, 8000, 16000, 30000];

export function offlineDelay(attempt) {
  return OFFLINE_BACKOFF_MS[Math.min(attempt, OFFLINE_BACKOFF_MS.length - 1)];
}

const isSettled = (status) => status != null && status !== 'unknown' && status !== 'probing';
export function isTransportFailure(error) {
  return error?.transport === true;
}

function sameConnection(a, b) {
  const keys = new Set([...Object.keys(a), ...Object.keys(b)]);
  for (const key of keys) {
    if (a[key] !== b[key] && JSON.stringify(a[key]) !== JSON.stringify(b[key])) return false;
  }
  return true;
}

export function keepUnchangedConnections(previous, next) {
  const known = new Map(previous.map((c) => [c.id, c]));
  const merged = next.map((c) => {
    const old = known.get(c.id);
    return old && sameConnection(old, c) ? old : c;
  });
  const untouched = merged.length === previous.length && merged.every((c, i) => c === previous[i]);
  return untouched ? previous : merged;
}

function changedDeviceIds(connections, deviceIds) {
  const stored = new Map(connections.map((c) => [c.id, c]));
  return new Map([...deviceIds].filter(([id, deviceId]) => deviceId && stored.get(id)?.deviceId !== deviceId));
}

function changedIdentities(connections, identities) {
  const stored = new Map(connections.map((c) => [c.id, c]));
  return new Map([...identities].filter(([id, identity]) => {
    const known = stored.get(id);
    return (
      (identity?.connectionId && identity.connectionId !== known?.connectionId) ||
      (identity?.ownDeviceId && identity.ownDeviceId !== known?.ownDeviceId)
    );
  }));
}

// Rejected-token handling lives in <AuthFailedBridge> because it needs router and toast context.
export function EndpointProvider({ children }) {
  const [connections, setConnectionsState] = useState([]);
  const setConnections = useCallback((next) => setConnectionsState((previous) => keepUnchangedConnections(previous, next)), []);
  const [activeId, setActiveId] = useState(null);
  const [probeState, setProbeState] = useState(() => new Map());
  const [versionState, setVersionState] = useState(() => new Map());
  const [updateState, setUpdateState] = useState(() => new Map());
  const [installState, setInstallState] = useState(() => new Map());
  const [roleState, setRoleState] = useState(() => new Map());
  const [ready, setReady] = useState(false);

  const activeEndpoint = useMemo(
    () => connections.find((c) => c.id === activeId) ?? null,
    [connections, activeId],
  );

  const probeByIdFrom = useCallback(async (list, id) => {
    const target = list.find((c) => c.id === id);
    if (!target) return 'unknown';
    // A settled status stays put while its retry runs, so a dropped host does not flip every reader each cycle.
    setProbeState((m) => {
      if (isSettled(m.get(id))) return m;
      const next = new Map(m);
      next.set(id, 'probing');
      return next;
    });
    const seeding = expectSeed(id, 'host.profile.summaries', {});
    let answer;
    try {
      answer = await probe(target, {
        onSummaries: (summaries) => {
          seeding.seed(summaries);
          seeding.done();
        },
      });
      if (answer.summaries) seeding.seed(answer.summaries);
    } finally {
      seeding.done();
    }
    const { status, version, updateAvailable, installer, selfUpdate, deviceId, role, connectionId, ownDeviceId } = answer;
    setProbeState((m) => {
      if (m.get(id) === status) return m;
      const next = new Map(m);
      next.set(id, status);
      return next;
    });
    setVersionState((m) => {
      if (version ? m.get(id) === version : !m.has(id)) return m;
      const next = new Map(m);
      if (version) next.set(id, version);
      else next.delete(id);
      return next;
    });
    setUpdateState((m) => {
      if (updateAvailable ? m.get(id) === updateAvailable : !m.has(id)) return m;
      const next = new Map(m);
      if (updateAvailable) next.set(id, updateAvailable);
      else next.delete(id);
      return next;
    });
    if (installer || typeof selfUpdate === 'boolean') {
      setInstallState((m) => {
        const next = new Map(m);
        next.set(id, { installer: installer ?? null, selfUpdate: selfUpdate ?? null });
        return next;
      });
    }
    // A failed/roleless probe (offline, old daemon) keeps the last-known role — only the daemon demotes, never a dropped connection.
    if (role) {
      setRoleState((m) => {
        const next = new Map(m);
        next.set(id, role);
        return next;
      });
      await setRoles(new Map([[id, role]]));
    }
    if (deviceId && deviceId !== target.deviceId) {
      const next = await setDeviceIds(new Map([[id, deviceId]]));
      setConnections(next.connections);
    }
    if ((connectionId && connectionId !== target.connectionId) || (ownDeviceId && ownDeviceId !== target.ownDeviceId)) {
      const next = await setIdentity(new Map([[id, { connectionId, ownDeviceId }]]));
      setConnections(next.connections);
    }
    return status;
  }, [setConnections]);

  // Cold-start probes ONLY the active; full-list probe lives in probeAllConnections (sheet on-open).
  const refresh = useCallback(async () => {
    const state = await loadConnections();
    setConnections(state.connections);
    setActiveId(state.active_id);
    setRoleState(rolesFromConnections(state.connections));
    setReady(true);
    if (state.active_id) {
      await probeByIdFrom(state.connections, state.active_id);
    }
  }, [probeByIdFrom, setConnections]);

  const probeAllConnections = useCallback(async () => {
    const state = await loadConnections();
    setConnections(state.connections);
    setActiveId(state.active_id);
    setReady(true);
    const { status, versions, updates = new Map(), installs = new Map(), deviceIds, roles = new Map(), identities = new Map() } = await probeAll(state.connections);
    setProbeState(status);
    setVersionState(versions);
    setUpdateState(updates);
    setInstallState((m) => new Map([...m, ...installs]));
    // Fresh probe roles overlay the persisted ones; an offline connection keeps its last-known role instead of vanishing from the map.
    setRoleState(new Map([...rolesFromConnections(state.connections), ...roles]));
    if (roles.size > 0) await setRoles(roles);
    const newDeviceIds = changedDeviceIds(state.connections, deviceIds);
    if (newDeviceIds.size > 0) {
      const next = await setDeviceIds(newDeviceIds);
      setConnections(next.connections);
    }
    const newIdentities = changedIdentities(state.connections, identities);
    if (newIdentities.size > 0) {
      const next = await setIdentity(newIdentities);
      setConnections(next.connections);
    }
  }, [setConnections]);

  useEffect(() => {
    refresh().catch(() => setReady(true));
  }, [refresh]);

  const connectionsRef = useRef(connections);
  connectionsRef.current = connections;

  // A dropped daemon has no liveness stream to recover on; terminal authentication states wait for user or host action. A throttled source waits a full minute: probing sooner only extends the daemon's window.
  const activeStatus = activeId ? (probeState.get(activeId) ?? 'unknown') : null;
  const [appActive, setAppActive] = useState(() => AppState.currentState !== 'background');
  useEffect(() => {
    if (!activeId || !appActive) return undefined;
    const rateLimited = activeStatus === RATE_LIMITED_STATUS;
    if (!rateLimited && activeStatus !== 'offline' && activeStatus !== 'unknown') return undefined;
    let attempt = 0;
    let timer = null;
    let stopped = false;
    const schedule = () => {
      timer = setTimeout(async () => {
        await probeByIdFrom(connectionsRef.current, activeId).catch(() => {});
        if (stopped) return;
        attempt += 1;
        schedule();
      }, rateLimited ? RATE_LIMITED_REPROBE_MS : offlineDelay(attempt));
    };
    schedule();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [activeId, activeStatus, appActive, probeByIdFrom]);

  const reprobingRef = useRef(false);
  const reprobeActive = useCallback(() => {
    if (!activeId || reprobingRef.current) return;
    reprobingRef.current = true;
    probeByIdFrom(connectionsRef.current, activeId)
      .catch(() => {})
      .finally(() => { reprobingRef.current = false; });
  }, [activeId, probeByIdFrom]);

  useEffect(() => {
    const sub = AppState.addEventListener('change', (next) => {
      setAppActive(next !== 'background');
      if (next === 'active') reprobeActive();
    });
    setAppActive(AppState.currentState !== 'background');
    return () => sub?.remove?.();
  }, [reprobeActive]);

  const setActive = useCallback(async (id) => {
    if (id === activeId) return;
    let list = connectionsRef.current;
    let target = list.find((c) => c.id === id);
    if (!target) {
      const state = await loadConnections();
      setConnections(state.connections);
      list = state.connections;
      target = list.find((c) => c.id === id);
    }
    if (!target) throw new Error(`unknown connection: ${id}`);
    // Drop the previous endpoint's pooled WS — its tokens won't auth on the new one and a stale socket holds an FD + battery for nothing.
    const prev = list.find((c) => c.id === activeId);
    if (prev) dropEndpointPool(prev);
    await setActiveConnection(id);
    setActiveId(id);
    probeByIdFrom(list, id).catch(() => {});
  }, [activeId, probeByIdFrom, setConnections]);

  const addConnection = useCallback(async (endpoint, options) => {
    await saveConnection({ ...endpoint, added_at: Date.now() }, options);
    await refresh();
  }, [refresh]);

  const rename = useCallback(async (id, name) => {
    await renameConnection(id, name);
    await refresh();
  }, [refresh]);

  const forget = useCallback(async (id) => {
    const target = connections.find((c) => c.id === id);
    if (target) dropEndpointPool(target);
    await removeConnection(id);
    if (target?.deviceId) {
      const stillUsed = connections.some(
        (c) => c.id !== id && c.deviceId === target.deviceId,
      );
      if (!stillUsed) {
        try {
          const { alnStateKey, clearState } = await import('../features/aln/state');
          await clearState(alnStateKey(target));
        } catch { /* */ }
      }
    }
    await refresh();
  }, [refresh, connections]);

  const unpair = useCallback(async () => {
    for (const c of connections) dropEndpointPool(c);
    const targets = [...connections];
    clearImageCache();
    await clearAll();
    try {
      const { alnStateKey, clearState } = await import('../features/aln/state');
      const cleared = new Set();
      for (const c of targets) {
        if (!c.deviceId) continue;
        const key = alnStateKey(c);
        if (cleared.has(key)) continue;
        cleared.add(key);
        await clearState(key);
      }
    } catch { /* */ }
    await refresh();
  }, [refresh, connections]);

  const probeOne = useCallback(
    (id) => probeByIdFrom(connections, id),
    [connections, probeByIdFrom],
  );

  const markConnectionStatus = useCallback((id, status) => {
    if (!id) return;
    setProbeState((current) => {
      const next = new Map(current);
      next.set(id, status);
      return next;
    });
  }, []);

  const activeEndpointRef = useRef(activeEndpoint);
  activeEndpointRef.current = activeEndpoint;
  const transportKey = activeEndpoint ? `${activeEndpoint.id}|${endpointHost(activeEndpoint)}|${activeEndpoint.token ?? ''}` : null;

  const call = useCallback(
    (method, params, options) => {
      const target = activeEndpointRef.current;
      if (!target) {
        return Promise.reject(new Error('No active daemon endpoint'));
      }
      return rpcCall(target, method, params, options).catch((error) => {
        if (isTransportFailure(error)) reprobeActive();
        throw error;
      });
    },
    [transportKey, reprobeActive],
  );

  const callStream = useCallback(
    (method, params, handlers) => {
      const target = activeEndpointRef.current;
      if (!target) {
        handlers?.onError?.(new Error('No active daemon endpoint'));
        return { cancel: () => {} };
      }
      return rpcCallStream(target, method, params, {
        ...handlers,
        onError: (error) => {
          if (isTransportFailure(error)) reprobeActive();
          handlers?.onError?.(error);
        },
      });
    },
    [transportKey, reprobeActive],
  );

  const activeRole = activeId ? (roleState.get(activeId) ?? null) : null;
  const value = useMemo(
    () => ({
      ready,
      connections,
      activeId,
      endpoint: activeEndpoint,
      probeState,
      versionState,
      updateState,
      installState,
      roleState,
      activeRole,
      setActive,
      addConnection,
      rename,
      forget,
      unpair,
      probeOne,
      markConnectionStatus,
      probeAll: probeAllConnections,
      call,
      callStream,
    }),
    [ready, connections, activeId, activeEndpoint, probeState, versionState, updateState, installState, roleState, activeRole, setActive, addConnection, rename, forget, unpair, probeOne, markConnectionStatus, probeAllConnections, call, callStream],
  );

  return <EndpointContext.Provider value={value}>{children}</EndpointContext.Provider>;
}
