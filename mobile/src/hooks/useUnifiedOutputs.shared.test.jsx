import { useEffect, useState } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render } from '@testing-library/react';

const h = vi.hoisted(() => ({ eventHandlers: new Set() }));

vi.mock('../lib/rpc', () => ({ call: vi.fn() }));
vi.mock('./useEvents', async () => {
  const { useEffect } = await import('react');
  return {
    useEventEffect: (_kinds, fn) => {
      useEffect(() => {
        h.eventHandlers.add(fn);
        return () => h.eventHandlers.delete(fn);
      }, [fn]);
    },
  };
});
vi.mock('../theme/ThemeContext', () => ({ useTheme: () => ({ colors: { accent: '#14110c' } }) }));

import { signalInbox } from '../features/aln/inboxSignal';
import { EndpointContext } from '../lib/EndpointContext';
import { call as rpcCall } from '../lib/rpc';
import { _resetUnifiedOutputs, _unifiedOutputsStoreCount, markAllUnifiedRead, useUnifiedOutputs } from './useUnifiedOutputs';

const HOME = { id: 'c1', name: 'home', ip: '1.1.1.1', port: 80 };
const PROFILES = [{ name: 'vera', accent: '#f00', shape: 'bell' }, { name: 'abby', accent: '#0f0' }];
const OUTPUTS = [
  { id: 'a1', profile: 'abby', created_at: 3, status: 'unread' },
  { id: 'v1', profile: 'vera', created_at: 2, status: 'unread' },
  { id: 'v0', profile: 'vera', created_at: 1, status: 'read' },
];

const refusal = (code) => Object.assign(new Error('refused'), { code });
const matching = (status) => OUTPUTS.filter((o) => !status || o.status === status);

function aggregating() {
  rpcCall.mockImplementation(async (_c, method, params) => {
    if (method === 'host.profile.summaries') return { profiles: PROFILES };
    if (method === 'host.outputs.list' && params.all) return { outputs: matching(params.status), aggregate: true };
    throw refusal(-32602);
  });
}

function predating(answerAggregate) {
  rpcCall.mockImplementation(async (_c, method, params) => {
    if (method === 'host.profile.summaries') return { profiles: PROFILES };
    if (!params.profile) return answerAggregate();
    return { outputs: matching(params.status).filter((o) => o.profile === params.profile).map(({ profile, ...rest }) => rest) };
  });
}

const asked = (method) => rpcCall.mock.calls.filter((c) => c[1] === method);
const lists = () => asked('host.outputs.list').map((c) => c[2]);

let seen;
let setValue;

let refreshOnMount = false;

function Reader({ slot, status }) {
  const outputs = useUnifiedOutputs({ status });
  seen[slot] = outputs;
  useEffect(() => {
    if (refreshOnMount) outputs.refresh();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  return null;
}

function Screen({ readers }) {
  const [value, setter] = useState({ connections: [HOME], probeState: new Map(), roleState: new Map([['c1', 'admin']]) });
  setValue = setter;
  return (
    <EndpointContext.Provider value={value}>
      {readers.map((status, slot) => <Reader key={slot} slot={slot} status={status} />)}
    </EndpointContext.Provider>
  );
}

const settle = (ms = 0) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });

async function mount(readers = ['unread', 'unread']) {
  seen = [];
  const view = render(<Screen readers={readers} />);
  await settle();
  return view;
}

function emitOutputCreated() {
  act(() => { for (const fn of [...h.eventHandlers]) fn({ event: 'output.created', data: {} }); });
}

beforeEach(() => {
  vi.useFakeTimers();
  rpcCall.mockReset();
  refreshOnMount = false;
  _resetUnifiedOutputs();
  h.eventHandlers.clear();
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe('useUnifiedOutputs · one aggregated round for every consumer', () => {
  it('two mounted consumers cost one summaries and one aggregated list', async () => {
    aggregating();
    await mount();
    expect(asked('host.profile.summaries')).toHaveLength(1);
    expect(lists()).toEqual([{ all: true, status: 'unread', limit: 500 }]);
    for (const reader of seen) {
      expect(reader.rows.map((r) => r.id)).toEqual(['a1', 'v1']);
      expect(reader.loading).toBe(false);
      expect(reader.unreachable).toBe(false);
    }
    expect(seen[0].rows[1]).toMatchObject({ profile: 'vera', accent: '#f00', shape: 'bell', connectionId: 'c1', connectionName: 'home' });
    expect(seen[0].rows).toBe(seen[1].rows);
  });

  it('an output event costs one more round, not one per consumer', async () => {
    aggregating();
    await mount();
    rpcCall.mockClear();

    emitOutputCreated();
    await settle(500);

    expect(asked('host.profile.summaries')).toHaveLength(1);
    expect(lists()).toHaveLength(1);
  });

  it('the notification poll signal costs one more round too', async () => {
    aggregating();
    await mount();
    rpcCall.mockClear();

    act(() => { signalInbox('c1'); });
    await settle(500);

    expect(asked('host.profile.summaries')).toHaveLength(1);
    expect(lists()).toHaveLength(1);
  });

  it('a pull to refresh from one consumer updates both with one round', async () => {
    aggregating();
    await mount();
    rpcCall.mockClear();
    OUTPUTS.unshift({ id: 'a2', profile: 'abby', created_at: 9, status: 'unread' });
    try {
      await act(async () => { await seen[0].refresh(); });
      expect(lists()).toHaveLength(1);
      expect(seen[1].rows.map((r) => r.id)).toEqual(['a2', 'a1', 'v1']);
    } finally {
      OUTPUTS.shift();
    }
  });

  it('the unread count and the full list share the summaries of a round', async () => {
    aggregating();
    await mount(['unread', undefined]);
    expect(asked('host.profile.summaries')).toHaveLength(1);
    expect(lists()).toEqual([{ all: true, status: 'unread', limit: 500 }, { all: true, limit: 500 }]);
    expect(seen[1].rows.map((r) => r.id)).toEqual(['a1', 'v1', 'v0']);
  });

  it('a change that lands while a round is in flight gets one round after it', async () => {
    let release;
    rpcCall.mockImplementation(async (_c, method) => {
      if (method === 'host.profile.summaries') return { profiles: PROFILES };
      return new Promise((resolve) => { release = () => resolve({ outputs: [], aggregate: true }); });
    });
    await mount();
    expect(lists()).toHaveLength(1);

    emitOutputCreated();
    await settle(500);
    expect(lists()).toHaveLength(1);

    aggregating();
    release();
    await settle();
    expect(lists()).toHaveLength(2);
    expect(seen[0].rows.map((r) => r.id)).toEqual(['a1', 'v1']);
  });

  it('keeps the rows on screen while a probe flip moves the consumers to a new round', async () => {
    aggregating();
    await mount();
    let release;
    rpcCall.mockImplementation(async (_c, method) => {
      if (method === 'host.profile.summaries') return { profiles: PROFILES };
      return new Promise((resolve) => { release = () => resolve({ outputs: [], aggregate: true }); });
    });

    act(() => setValue((value) => ({ ...value, probeState: new Map([['c1', 'offline']]) })));
    await settle();
    expect(seen[0].rows.map((r) => r.id)).toEqual(['a1', 'v1']);
    expect(seen[0].loading).toBe(true);

    release();
    await settle();
    expect(seen[0].rows).toEqual([]);
    expect(seen[0].loading).toBe(false);
  });
});

describe('useUnifiedOutputs · a daemon that predates the aggregate', () => {
  it.each([
    ['refuses the parameters', () => { throw refusal(-32602); }],
    ['does not know the verb', () => { throw refusal(-32601); }],
    ['answers without the aggregate marker', () => ({ outputs: [] })],
  ])('lists per profile when it %s, and does not ask for the aggregate again', async (_name, answerAggregate) => {
    predating(answerAggregate);
    await mount();

    expect(asked('host.profile.summaries')).toHaveLength(1);
    expect(lists()).toEqual([
      { all: true, status: 'unread', limit: 500 },
      { profile: 'vera', status: 'unread', limit: 100 },
      { profile: 'abby', status: 'unread', limit: 100 },
    ]);
    expect(seen[0].rows.map((r) => r.id)).toEqual(['a1', 'v1']);
    expect(seen[0].rows[0]).toMatchObject({ profile: 'abby', accent: '#0f0', connectionId: 'c1' });
    expect(seen[0].unreachable).toBe(false);

    rpcCall.mockClear();
    await act(async () => { await seen[0].refresh(); });

    expect(asked('host.profile.summaries')).toHaveLength(1);
    expect(lists()).toEqual([
      { profile: 'vera', status: 'unread', limit: 100 },
      { profile: 'abby', status: 'unread', limit: 100 },
    ]);
  });

  it('a daemon that did not answer is unreachable, not old: the next round asks for the aggregate again', async () => {
    rpcCall.mockImplementation(async (_c, method) => {
      if (method === 'host.profile.summaries') return { profiles: PROFILES };
      throw Object.assign(new Error('timeout'), { code: -32000, transport: true });
    });
    await mount();
    expect(lists()).toHaveLength(1);
    expect(seen[0].unreachable).toBe(true);

    aggregating();
    rpcCall.mockClear();
    await act(async () => { await seen[0].refresh(); });

    expect(lists()).toEqual([{ all: true, status: 'unread', limit: 500 }]);
    expect(seen[0].unreachable).toBe(false);
    expect(seen[0].rows.map((r) => r.id)).toEqual(['a1', 'v1']);
  });
});

describe('useUnifiedOutputs · a busy profile does not hide another', () => {
  const busy = Array.from({ length: 120 }, (_, i) => ({ id: `v${i}`, profile: 'vera', created_at: 1000 + i, status: 'unread' }));
  const quiet = Array.from({ length: 3 }, (_, i) => ({ id: `a${i}`, profile: 'abby', created_at: i, status: 'unread' }));

  function clamping() {
    rpcCall.mockImplementation(async (_c, method, params) => {
      if (method === 'host.profile.summaries') return { profiles: PROFILES };
      const newestFirst = [...busy, ...quiet].sort((a, b) => b.created_at - a.created_at);
      return { outputs: newestFirst.slice(0, params.limit), aggregate: true };
    });
  }

  it('shows the unread rows of a quiet profile behind more than a hundred newer ones', async () => {
    clamping();
    await mount(['unread']);
    expect(seen[0].rows).toHaveLength(123);
    expect(seen[0].rows.filter((r) => r.profile === 'abby')).toHaveLength(3);
  });

  it('names every profile of the connection, so mark all read reaches one with no row on screen', async () => {
    clamping();
    await mount(['unread']);
    expect(seen[0].profiles).toEqual([{ connectionId: 'c1', profile: 'vera' }, { connectionId: 'c1', profile: 'abby' }]);

    const rpc = vi.fn(async () => ({ count: 1 }));
    const onlyBusy = seen[0].rows.filter((r) => r.profile === 'vera');
    await markAllUnifiedRead(onlyBusy, [HOME], rpc, seen[0].profiles);
    expect(rpc.mock.calls.map((c) => `${c[1]}:${c[2].profile}`).sort()).toEqual([
      'host.outputs.mark_all_read:abby',
      'host.outputs.mark_all_read:vera',
    ]);
  });

  it('names the profiles on a daemon that lists per profile too', async () => {
    predating(() => { throw refusal(-32602); });
    await mount(['unread']);
    expect(seen[0].profiles).toEqual([{ connectionId: 'c1', profile: 'vera' }, { connectionId: 'c1', profile: 'abby' }]);
  });
});

describe('useUnifiedOutputs · a refresh that adds nothing', () => {
  it('a screen that refreshes as it mounts costs one round', async () => {
    aggregating();
    refreshOnMount = true;
    await mount(['unread']);
    expect(asked('host.profile.summaries')).toHaveLength(1);
    expect(lists()).toHaveLength(1);
    expect(seen[0].rows.map((r) => r.id)).toEqual(['a1', 'v1']);
  });

  it('a refresh kept from an unmounted screen reads nothing and leaves no store behind', async () => {
    aggregating();
    const view = await mount(['unread']);
    const stale = seen[0].refresh;
    view.unmount();
    rpcCall.mockClear();

    await act(async () => { await stale(); });

    expect(rpcCall).not.toHaveBeenCalled();
    expect(_unifiedOutputsStoreCount()).toBe(0);
  });
});
