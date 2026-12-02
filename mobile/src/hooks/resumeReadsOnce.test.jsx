import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useEffect } from 'react';
import { act, cleanup, render } from '@testing-library/react';
import { AppState } from 'react-native';

const h = vi.hoisted(() => ({
  appListeners: [],
  state: 'active',
  asked: [],
  stream: null,
  summariesFails: false,
  version: null,
}));

vi.mock('react-native', () => ({
  Platform: { OS: 'ios', constants: { Model: 'test' } },
  AppState: {
    get currentState() { return h.state; },
    addEventListener: (_name, fn) => {
      h.appListeners.push(fn);
      return { remove: () => { h.appListeners = h.appListeners.filter((x) => x !== fn); } };
    },
  },
}));
vi.mock('expo-constants', () => ({ default: { expoConfig: { version: '1.0.0' } } }));
vi.mock('../theme/ThemeContext', () => ({ useTheme: () => ({ colors: { accent: '#14110c' } }) }));
vi.mock('../lib/profileReady', () => ({ profileEmptyState: () => 'ready' }));
vi.mock('./useCachedImage', () => ({ clearImageCache: () => {} }));

vi.mock('../lib/rpc', async (original) => ({
  ...(await original()),
  call: async (_endpoint, method) => {
    h.asked.push(method);
    if (method === 'host.profile.summaries') {
      if (h.summariesFails) throw Object.assign(new Error('socket closed'), { transport: true });
      return { profiles: [{ name: 'doc', latest_session: { updated_at: 10 } }] };
    }
    if (method === 'host.workgroups.list') return { workgroups: [] };
    if (method === 'host.version') return h.version ?? { version: '0.19.60', role: 'admin' };
    return {};
  },
  callStream: (_endpoint, _method, _params, handlers) => {
    h.stream = handlers;
    return { cancel: () => {} };
  },
  dropEndpointPool: () => {},
}));

const STORED = {
  v: 1,
  active_id: 'home',
  connections: [{ id: 'home', name: 'home', ip: '100.0.0.1', port: 49200, token: 't', role: 'admin' }],
};

vi.mock('../lib/store', () => ({
  loadConnections: async () => structuredClone(STORED),
  rolesFromConnections: (connections) => new Map(connections.map((c) => [c.id, c.role])),
  setRoles: async () => structuredClone(STORED),
  setDeviceIds: async () => structuredClone(STORED),
  setIdentity: async () => structuredClone(STORED),
}));

import { EndpointProvider } from '../lib/EndpointProvider';
import { FRESH_MS, _resetDaemonDataCache } from './useDaemonData';
import { EventsProvider } from './useEvents';
import { useInbox } from './useInbox';
import { INBOX_VISIT, useInboxEvents } from './useInboxEvents';

let inbox;

function Inbox() {
  inbox = useInbox();
  useInboxEvents(inbox.invalidate);
  const { refresh } = inbox;
  useEffect(() => { refresh(INBOX_VISIT); }, [refresh]);
  useEffect(() => {
    const sub = AppState.addEventListener('change', (state) => {
      if (state === 'active') refresh(INBOX_VISIT);
    });
    return () => sub.remove();
  }, [refresh]);
  return null;
}

const count = (method) => h.asked.filter((m) => m === method).length;

async function settle(ms = 0) {
  for (let i = 0; i < 6; i += 1) await act(async () => { await vi.advanceTimersByTimeAsync(0); });
  if (ms) await act(async () => { await vi.advanceTimersByTimeAsync(ms); });
  for (let i = 0; i < 6; i += 1) await act(async () => { await vi.advanceTimersByTimeAsync(0); });
}

function setAppState(state) {
  h.state = state;
  act(() => { for (const fn of [...h.appListeners]) fn(state); });
}

async function frame(payload) {
  act(() => { h.stream.onFrame(payload); });
  await settle(800);
}

async function open() {
  render(<EndpointProvider><EventsProvider><Inbox /></EventsProvider></EndpointProvider>);
  await settle();
  await frame({ event: 'subscribed', next_seq: 5 });
}

beforeEach(() => {
  vi.useFakeTimers();
  _resetDaemonDataCache();
  h.appListeners = [];
  h.state = 'active';
  h.asked = [];
  h.stream = null;
  h.summariesFails = false;
  h.version = null;
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe('each list is asked for once', () => {
  it('opening the app reads the profiles once, through the probe', async () => {
    await open();
    expect(inbox.items.map((i) => i.id)).toEqual(['doc']);
    expect(inbox.loading).toBe(false);
    expect(count('host.profile.summaries')).toBe(1);
    expect(count('host.workgroups.list')).toBe(1);
  });

  it('coming back from the background with a stream reconnect reads each list once', async () => {
    await open();
    await settle(FRESH_MS * 5);
    h.asked = [];

    setAppState('background');
    setAppState('active');
    await settle();
    await frame({ event: 'subscribed', next_seq: 5 });

    expect(count('host.profile.summaries')).toBe(1);
    expect(count('host.workgroups.list')).toBe(1);
  });

  it('still reads the profiles on return when the probe could not', async () => {
    await open();
    await settle(FRESH_MS * 5);
    h.asked = [];
    h.summariesFails = true;

    setAppState('background');
    setAppState('active');
    await settle();

    expect(count('host.profile.summaries')).toBe(2);
  });

  it('a session change one second after a read still reads the profiles, and leaves the workgroups alone', async () => {
    await open();
    await settle(FRESH_MS * 5);
    setAppState('background');
    setAppState('active');
    await settle(1000);
    h.asked = [];

    await frame({ event: 'session_changed', data: { profile: 'doc', id: 's1' }, seq: 6 });

    expect(count('host.profile.summaries')).toBe(1);
    expect(count('host.workgroups.list')).toBe(0);
  });

  it('a workgroup post one second after a read still reads both lists', async () => {
    await open();
    await settle(1000);
    h.asked = [];

    await frame({ event: 'wg.post', data: { wg_id: 'alpha' }, seq: 6 });

    expect(count('host.profile.summaries')).toBe(1);
    expect(count('host.workgroups.list')).toBe(1);
  });
});

describe('the profiles paint before the probe is over', () => {
  it('shows the roster while the version request is still out', async () => {
    h.version = new Promise(() => {});
    render(<EndpointProvider><EventsProvider><Inbox /></EventsProvider></EndpointProvider>);
    await settle();

    expect(count('host.version')).toBe(1);
    expect(inbox.items.map((i) => i.id)).toEqual(['doc']);
    expect(inbox.loading).toBe(false);
    expect(count('host.profile.summaries')).toBe(1);
  });
});
