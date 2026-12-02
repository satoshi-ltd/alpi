import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, renderHook } from '@testing-library/react';

import { TURN_ECHO_MS, namesOpenSession, useSessionRefresh } from './useSessionRefresh';

const changed = (id, extra = {}) => ({ event: 'session_changed', data: { profile: 'doc', ...(id ? { id } : {}), ...extra } });

function mount(sessionId = 's1') {
  const refreshList = vi.fn();
  const refreshSession = vi.fn();
  const view = renderHook(() => useSessionRefresh({ sessionId, refreshList, refreshSession }));
  const finishTurn = (id) => {
    view.result.current.turnFinished(id);
    refreshList();
    refreshSession(id);
  };
  return { refreshList, refreshSession, finishTurn, api: () => view.result.current };
}

const wait = (ms) => act(() => { vi.advanceTimersByTime(ms); });

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

describe('namesOpenSession', () => {
  it('holds for the open session, an event without an id and a thread without a session', () => {
    expect(namesOpenSession('s1', 's1')).toBe(true);
    expect(namesOpenSession(null, 's1')).toBe(true);
    expect(namesOpenSession('s2', null)).toBe(true);
    expect(namesOpenSession('s2', 's1')).toBe(false);
  });
});

describe('useSessionRefresh', () => {
  it('reads the list alone when another session changed and both when the open one did', () => {
    const { refreshList, refreshSession, api } = mount();
    act(() => api().onSessionChanged(changed('s2')));
    wait(400);
    expect(refreshList).toHaveBeenCalledTimes(1);
    expect(refreshSession).not.toHaveBeenCalled();

    act(() => api().onSessionChanged(changed('s2')));
    act(() => api().onSessionChanged(changed('s1')));
    wait(400);
    expect(refreshList).toHaveBeenCalledTimes(2);
    expect(refreshSession).toHaveBeenCalledTimes(1);
  });

  it('a turn that finishes while its own event is still queued reads once', () => {
    const { refreshList, refreshSession, finishTurn, api } = mount();
    act(() => api().onSessionChanged(changed('s1', { in_flight: false })));
    wait(100);
    act(() => finishTurn('s1'));
    wait(1000);
    expect(refreshSession).toHaveBeenCalledTimes(1);
    expect(refreshList).toHaveBeenCalledTimes(1);
  });

  it('a turn that finishes before its event arrives reads once', () => {
    const { refreshList, refreshSession, finishTurn, api } = mount();
    act(() => finishTurn('s1'));
    wait(150);
    act(() => api().onSessionChanged(changed('s1', { in_flight: false })));
    wait(1000);
    expect(refreshSession).toHaveBeenCalledTimes(1);
    expect(refreshList).toHaveBeenCalledTimes(1);
  });

  it('a finished turn keeps a queued read that another session asked for', () => {
    const { refreshList, refreshSession, finishTurn, api } = mount();
    act(() => api().onSessionChanged(changed('s2')));
    act(() => api().onSessionChanged(changed('s1')));
    act(() => finishTurn('s1'));
    wait(400);
    expect(refreshList).toHaveBeenCalledTimes(2);
    expect(refreshSession).toHaveBeenCalledTimes(2);
  });

  it('a finished turn keeps a queued read that named no session', () => {
    const { refreshSession, finishTurn, api } = mount();
    act(() => api().refresh());
    act(() => finishTurn('s1'));
    wait(400);
    expect(refreshSession).toHaveBeenCalledTimes(2);
  });

  it('reads again for a new turn, another session or an event past the echo window', () => {
    const { refreshList, refreshSession, finishTurn, api } = mount();
    act(() => finishTurn('s1'));
    act(() => api().onSessionChanged(changed('s1', { in_flight: true })));
    wait(400);
    expect(refreshSession).toHaveBeenCalledTimes(2);

    act(() => finishTurn('s1'));
    act(() => api().onSessionChanged(changed('s2')));
    wait(400);
    expect(refreshList).toHaveBeenCalledTimes(4);

    act(() => finishTurn('s1'));
    wait(TURN_ECHO_MS);
    act(() => api().onSessionChanged(changed('s1', { in_flight: false })));
    wait(400);
    expect(refreshSession).toHaveBeenCalledTimes(5);
  });
});
