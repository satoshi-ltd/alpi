// Per-device unread state; daemon is never involved.

import { useCallback, useEffect, useState } from 'react';
import * as SecureStore from 'expo-secure-store';

const STORAGE_KEY = 'alpi.read-state.v1';
const STALE_WORKGROUP_KEY = /^[^:]*:workgroup:/;

let cache = {};
let loaded = false;
const listeners = new Set();

async function ensureLoaded() {
  if (loaded) return cache;
  let persisted = {};
  try {
    const raw = await SecureStore.getItemAsync(STORAGE_KEY);
    persisted = raw ? JSON.parse(raw) : {};
  } catch {
    persisted = {};
  }
  if (!persisted || typeof persisted !== 'object') persisted = {};
  persisted = Object.fromEntries(Object.entries(persisted).filter(([key]) => !STALE_WORKGROUP_KEY.test(key)));
  if (!loaded) {
    cache = { ...persisted, ...cache };
    loaded = true;
  }
  return cache;
}

// Marks made before the keychain answered stay in the cache and win over the persisted ones.
function snapshot() {
  return cache;
}

function emit() {
  for (const fn of listeners) {
    try { fn(snapshot()); } catch { /* */ }
  }
}

// SecureStore writes hit the native keychain; coalesce bursts to a single trailing write.
let persistTimer = null;
const PERSIST_DEBOUNCE_MS = 250;
function schedulePersist() {
  if (persistTimer) return;
  persistTimer = setTimeout(async () => {
    persistTimer = null;
    try {
      await ensureLoaded();
      await SecureStore.setItemAsync(STORAGE_KEY, JSON.stringify(cache));
    } catch { /* */ }
  }, PERSIST_DEBOUNCE_MS);
}

function setKey(key, ts) {
  if (!key) return;
  const next = ts ?? Math.floor(Date.now() / 1000);
  const prev = snapshot()[key];
  if (prev === next) return;
  cache = { ...cache, [key]: next };
  schedulePersist();
  emit();
}

function isUnread(key, latestTs) {
  if (!key || !latestTs) return false;
  return latestTs > (snapshot()[key] ?? 0);
}

const safeConn = (connId) => connId || 'local';
const profileKey = (connId, name) => (name ? `${safeConn(connId)}:profile:${name}` : '');

export function markProfileRead(connId, name, ts) {
  setKey(profileKey(connId, name), ts);
}

export function isProfileUnread(connId, name, sessionUpdatedAt) {
  return isUnread(profileKey(connId, name), sessionUpdatedAt);
}

// Drop in-memory cache (sign-out path); SecureStore deletion is the caller's job.
export function resetReadState() {
  cache = {};
  loaded = false;
  if (persistTimer) {
    clearTimeout(persistTimer);
    persistTimer = null;
  }
  for (const fn of listeners) {
    try { fn({}); } catch { /* */ }
  }
}

export function useReadState(connId) {
  const [revision, force] = useState(0);
  useEffect(() => {
    let cancelled = false;
    ensureLoaded().then(() => {
      if (!cancelled) force((n) => n + 1);
    });
    const fn = () => force((n) => n + 1);
    listeners.add(fn);
    return () => {
      cancelled = true;
      listeners.delete(fn);
    };
  }, []);
  const checkProfile = useCallback(
    (name, ts) => isProfileUnread(connId, name, ts),
    [connId],
  );
  return { checkProfile, revision };
}
