import { defaultAsTwin } from '../../../common/shapes.mjs';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import { useEndpoint } from '../lib/EndpointContext';
import { endpointUrl } from '../lib/endpoint.js';
import { call as rpcCall } from '../lib/rpc';
import { useEventEffect } from './useEvents';
import { onInboxSignal } from '../features/aln/inboxSignal';
import { useTheme } from '../theme/ThemeContext';
import { EMPTY } from '../../../common/emptyCopy.mjs';
import { applyEdits, useProfileEdits } from '../lib/optimisticProfiles';

const LIMIT = 100;
// MAX_OUTPUTS in alpi/outputs.py: the daemon clamps the aggregate to it, and a lower ask lets one busy profile push another's unread rows out.
const AGGREGATE_LIMIT = 500;
const JOIN_WINDOW_MS = 50;
const PER_CALL_TIMEOUT_MS = 8000;

export function mergeOutputs(perConnection) {
  return perConnection
    .flat()
    .sort((a, b) => (b.created_at ?? 0) - (a.created_at ?? 0));
}

// Members can't list outputs (daemon rejects) — never ask; roleState is empty pre-probe, so a connection joins the fan-out only once probed admin.
export function adminConnectionsOf(connections, roleState) {
  return (connections ?? []).filter((c) => roleState?.get?.(c.id) === 'admin');
}

export function isMemberOnly(endpoint, connections, roleState) {
  const list = connections ?? [];
  return !!endpoint && list.length > 0 && list.every((c) => roleState?.get?.(c.id) === 'member');
}

function connectionKey(connection) {
  return `${connection.id}|${endpointUrl(connection)}`;
}

const profileReads = new Map();

function readProfiles(connection, rpc, defaultAccent) {
  const key = connectionKey(connection);
  const shared = rpc === rpcCall ? profileReads.get(key) : null;
  if (shared) return shared;
  const read = rpc(connection, 'host.profile.summaries', {}, { timeoutMs: PER_CALL_TIMEOUT_MS })
    .then((res) => {
      const profiles = (res?.profiles ?? []).map(defaultAsTwin(defaultAccent)).map((p) => ({ name: p.name, accent: p.accent ?? null, shape: p.shape }));
      return profiles.length ? profiles : [defaultAsTwin(defaultAccent)({ name: 'default' })];
    });
  if (rpc === rpcCall) {
    profileReads.set(key, read);
    const forget = () => { if (profileReads.get(key) === read) profileReads.delete(key); };
    read.then(forget, forget);
  }
  return read;
}

function tagged(output, profile, connection) {
  return {
    ...output,
    profile: output.profile || profile.name,
    accent: profile.accent,
    shape: profile.shape,
    connectionId: connection.id,
    connectionName: connection.name,
  };
}

async function listPerProfile(connection, status, rpc, profiles) {
  const lists = await Promise.all(
    profiles.map((p) =>
      rpc(
        connection,
        'host.outputs.list',
        { profile: p.name, ...(status ? { status } : {}), limit: LIMIT },
        { timeoutMs: PER_CALL_TIMEOUT_MS },
      )
        .then((res) => (res?.outputs ?? []).map((o) => tagged(o, p, connection)))
        .catch(() => null),
    ),
  );
  return { rows: lists.filter(Boolean).flat(), ok: lists.every(Boolean) };
}

export async function fetchConnectionOutputs(connection, status, rpc = rpcCall, defaultAccent = null) {
  if (!endpointUrl(connection)) return { rows: [], ok: false };
  let profiles;
  try {
    profiles = await readProfiles(connection, rpc, defaultAccent);
  } catch {
    return { rows: [], ok: false };
  }
  return listPerProfile(connection, status, rpc, profiles);
}

const withoutAggregate = new Set();

function refusesAggregate(error) {
  return error?.code === -32602 || error?.code === -32601;
}

export async function readConnectionOutputs(connection, status, rpc = rpcCall, defaultAccent = null) {
  const unreachable = { rows: [], ok: false, profiles: [] };
  if (!endpointUrl(connection)) return unreachable;
  const key = connectionKey(connection);
  const perProfile = async (profiles) => ({ ...(await listPerProfile(connection, status, rpc, profiles)), profiles: profiles.map((p) => p.name) });
  if (withoutAggregate.has(key)) {
    try {
      return await perProfile(await readProfiles(connection, rpc, defaultAccent));
    } catch {
      return unreachable;
    }
  }
  const [profilesRead, listRead] = await Promise.allSettled([
    readProfiles(connection, rpc, defaultAccent),
    rpc(connection, 'host.outputs.list', { all: true, ...(status ? { status } : {}), limit: AGGREGATE_LIMIT }, { timeoutMs: PER_CALL_TIMEOUT_MS }),
  ]);
  if (profilesRead.status === 'rejected') return unreachable;
  const profiles = profilesRead.value;
  const aggregated = listRead.status === 'fulfilled' && listRead.value?.aggregate === true && Array.isArray(listRead.value.outputs);
  if (aggregated) {
    const byName = new Map(profiles.map((p) => [p.name, p]));
    const rows = listRead.value.outputs.map((o) => {
      const name = o.profile || 'default';
      return tagged(o, byName.get(name) ?? { name, accent: null, shape: undefined }, connection);
    });
    return { rows, ok: true, profiles: profiles.map((p) => p.name) };
  }
  if (listRead.status === 'rejected' && !refusesAggregate(listRead.reason)) return { ...unreachable, profiles: profiles.map((p) => p.name) };
  withoutAggregate.add(key);
  return perProfile(profiles);
}

// name+status in the signature so a rename or probe flip re-fans-out (re-tagging connectionName, dropping an offline daemon's stale rows).
export function connectionsSignature(connections, probeState) {
  const statusOf = (id) =>
    (probeState && typeof probeState.get === 'function' ? probeState.get(id) : undefined) ?? '';
  return (connections ?? [])
    .map((c) => `${c.id}:${c.name}:${endpointUrl(c)}:${statusOf(c.id)}`)
    .join('|');
}

export function settledStatuses(previous, probeState) {
  const next = new Map();
  const ids = new Set([...(previous?.keys() ?? []), ...(probeState?.keys?.() ?? [])]);
  for (const id of ids) {
    const seen = probeState?.get?.(id);
    next.set(id, seen === undefined || seen === 'probing' ? previous?.get(id) ?? '' : seen);
  }
  return next;
}

export function overlayProfileEdits(rows) {
  let touched = false;
  const next = rows.map((row) => {
    const shown = applyEdits({ name: row.profile, accent: row.accent, shape: row.shape }, row.connectionId, { existingOnly: true });
    if (shown.accent === row.accent && shown.shape === row.shape) return row;
    touched = true;
    return { ...row, accent: shown.accent, shape: shown.shape };
  });
  return touched ? next : rows;
}

const IDLE = { rows: [], profiles: [], loading: false, unreachable: false, unreachableCount: 0, settled: false };
const EVENT_DELAY_MS = 500;
const EVENT_MAX_WAIT_MS = EVENT_DELAY_MS * 4;
const stores = new Map();

export function _unifiedOutputsStoreCount() {
  return stores.size;
}

export function _resetUnifiedOutputs() {
  for (const store of stores.values()) clearTimeout(store.timer);
  stores.clear();
  withoutAggregate.clear();
  profileReads.clear();
}

function storeFor(key) {
  let store = stores.get(key);
  if (!store) {
    store = { ...IDLE, connections: [], status: undefined, accent: null, inflight: null, startedAt: 0, again: false, timer: null, deadline: 0, listeners: new Set() };
    stores.set(key, store);
  }
  return store;
}

function shown(store) {
  return { rows: store.rows, profiles: store.profiles, loading: store.loading, unreachable: store.unreachable, unreachableCount: store.unreachableCount, settled: store.settled };
}

// A store that has not answered yet shows what was on screen: a probe flip or a rename moves the consumer to a new store and must not blank the list.
function over(previous, next) {
  if (!next) return { ...previous, loading: true };
  return next.settled ? next : { ...previous, loading: next.loading };
}

function publish(store) {
  const snap = shown(store);
  for (const listener of store.listeners) listener(snap);
}

async function readRounds(store) {
  do {
    store.again = false;
    store.startedAt = Date.now();
    const connections = store.connections;
    const results = await Promise.all(
      connections.map((c) => readConnectionOutputs(c, store.status, rpcCall, store.accent).catch(() => ({ rows: [], ok: false, profiles: [] }))),
    );
    if (!store.again) {
      store.rows = mergeOutputs(results.map((r) => r.rows));
      store.profiles = results.flatMap((r, i) => r.profiles.map((profile) => ({ connectionId: connections[i].id, profile })));
      store.unreachableCount = results.filter((r) => !r.ok).length;
      store.unreachable = store.unreachableCount > 0;
      store.settled = true;
    }
  } while (store.again);
}

// A mount, or a request within JOIN_WINDOW_MS of the round's start, joins it; a later one gets one more round, since that reply may predate the change.
function load(store, { join = false } = {}) {
  if (store.inflight) {
    if (!join && Date.now() - store.startedAt > JOIN_WINDOW_MS) store.again = true;
    return store.inflight;
  }
  store.loading = true;
  publish(store);
  const settle = () => {
    store.inflight = null;
    store.loading = false;
    publish(store);
  };
  store.inflight = readRounds(store).then(settle, settle);
  return store.inflight;
}

function loadSoon(store) {
  const now = Date.now();
  if (!store.timer) store.deadline = now + EVENT_MAX_WAIT_MS;
  clearTimeout(store.timer);
  store.timer = setTimeout(() => {
    store.timer = null;
    if (store.listeners.size) load(store);
  }, Math.min(EVENT_DELAY_MS, Math.max(0, store.deadline - now)));
}

export function useUnifiedOutputs({ status } = {}) {
  const { connections, probeState, roleState } = useEndpoint();
  const { colors } = useTheme();

  const adminConnections = useMemo(
    () => adminConnectionsOf(connections, roleState),
    [connections, roleState],
  );
  const settledRef = useRef(new Map());
  const connSig = useMemo(() => {
    settledRef.current = settledStatuses(settledRef.current, probeState);
    return connectionsSignature(adminConnections, settledRef.current);
  }, [adminConnections, probeState]);

  // Demotion of the last admin flips the key to null, so a round started while admin lands in a store nobody shows.
  const key = adminConnections.length ? `${status ?? ''}|${colors.accent ?? ''}|${connSig}` : null;
  const known = (k) => (stores.has(k) ? shown(stores.get(k)) : null);
  const [snap, setSnap] = useState(() => (key ? over(IDLE, known(key)) : IDLE));
  const [trackedKey, setTrackedKey] = useState(key);
  if (trackedKey !== key) {
    setTrackedKey(key);
    setSnap((previous) => (key ? over(previous, known(key)) : IDLE));
  }
  const keyRef = useRef(key);
  keyRef.current = key;

  const sourceRef = useRef(null);
  sourceRef.current = { connections: adminConnections, status, accent: colors.accent };
  const subscribed = useCallback(() => {
    const store = keyRef.current ? stores.get(keyRef.current) : null;
    return store?.listeners.size ? Object.assign(store, sourceRef.current) : null;
  }, []);

  useEffect(() => {
    if (!key) return undefined;
    const store = Object.assign(storeFor(key), sourceRef.current);
    const listener = (next) => {
      if (keyRef.current === key) setSnap((previous) => over(previous, next));
    };
    store.listeners.add(listener);
    listener(shown(store));
    load(store, { join: true });
    return () => {
      store.listeners.delete(listener);
      if (store.listeners.size) return;
      clearTimeout(store.timer);
      store.timer = null;
      if (stores.get(key) === store) stores.delete(key);
    };
  }, [key]);

  const refresh = useCallback(async () => {
    const store = subscribed();
    if (store) await load(store);
  }, [key, subscribed]); // eslint-disable-line react-hooks/exhaustive-deps

  // The active connection streams its output events; the notification poll signals every other connection's.
  const refreshSoon = useCallback(() => {
    const store = subscribed();
    if (store) loadSoon(store);
  }, [subscribed]);
  useEventEffect(['output.created', 'output.updated'], refreshSoon);
  useEffect(() => onInboxSignal(() => refreshSoon()), [refreshSoon]);

  const editsVersion = useProfileEdits();
  const shownRows = useMemo(() => overlayProfileEdits(snap.rows), [snap.rows, editsVersion]); // eslint-disable-line react-hooks/exhaustive-deps

  return {
    rows: shownRows,
    profiles: snap.profiles,
    loading: snap.loading,
    refresh,
    hasAdmin: adminConnections.length > 0,
    unreachable: snap.unreachable,
    unreachableCount: snap.unreachableCount,
  };
}

export function outputsSubtitle({
  memberOnly,
  unreachable,
  unreachableCount = 0,
  connectionCount = 0,
  unreadCount = 0,
  hasRows,
}) {
  if (memberOnly) return 'Member';
  if (unreachable && !hasRows && unreachableCount >= connectionCount) return 'Unreachable';
  if (unreachable) return unreadCount > 0 ? `${unreadCount} unread · partial` : 'Partial';
  return unreadCount > 0 ? `${unreadCount} unread` : 'Inbox zero';
}

export function outputsEmptyState({
  memberOnly,
  hasAdmin,
  paired,
  unreachable,
  unreachableCount = 0,
  connectionCount = 0,
}) {
  if (memberOnly) {
    return {
      title: 'Notifications unavailable',
      detail: 'The notifications inbox is available to admin connections; this device is paired as a member.',
    };
  }
  if (unreachable) {
    if (connectionCount - unreachableCount > 0) {
      return {
        title: 'Some daemons did not answer',
        detail: `${unreachableCount} of ${connectionCount} daemons did not answer. Anything waiting on them is missing from this list. Pull down to retry.`,
      };
    }
    return {
      title: 'Daemon unreachable',
      detail: 'This phone could not reach your daemon, so notifications waiting there are not shown. Check it is running, then pull down to retry.',
      mark: 'unreachable',
    };
  }
  if (hasAdmin) {
    return {
      title: EMPTY.notifications.title,
      detail: EMPTY.notifications.hint,
      mark: 'notifications',
    };
  }
  return {
    title: paired ? 'Connecting…' : 'Not paired',
    detail: paired
      ? 'Notifications appear once your daemons respond.'
      : 'Pair this phone to a daemon to see your notifications.',
  };
}

export async function markAllUnifiedRead(rows, connections, rpc = rpcCall, knownProfiles = []) {
  const byId = new Map(connections.map((c) => [c.id, c]));
  const pairs = new Map();
  for (const r of [...rows, ...knownProfiles]) {
    const key = `${r.connectionId}:${r.profile}`;
    if (!pairs.has(key)) pairs.set(key, { connectionId: r.connectionId, profile: r.profile });
  }
  let total = 0;
  await Promise.all(
    Array.from(pairs.values()).map(async ({ connectionId, profile }) => {
      const conn = byId.get(connectionId);
      if (!conn) return;
      try {
        const res = await rpc(conn, 'host.outputs.mark_all_read', { profile });
        total += res?.count ?? 0;
      } catch {
        /* */
      }
    }),
  );
  return total;
}
