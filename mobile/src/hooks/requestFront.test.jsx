import { act, cleanup, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { useRequestFront } from './requestFront';

const live = { request_id: 'l' };
const paused = { request_id: 'p', parked: true };
const sheet = (domain, request = null) => renderHook(({ request: r }) => useRequestFront(domain, r), { initialProps: { request } });

beforeEach(() => vi.useFakeTimers());
afterEach(() => {
  cleanup();
  vi.runAllTimers();
  vi.useRealTimers();
});

describe('useRequestFront', () => {
  it('takes a paused approval off for a live question, waits for its exit, and gives it back after', () => {
    const approval = sheet('approval', paused);
    const question = sheet('clarification');
    expect(approval.result.current).toBe(true);
    question.rerender({ request: live });
    expect([approval.result.current, question.result.current]).toEqual([false, false]);
    act(() => vi.advanceTimersByTime(2_000));
    expect([approval.result.current, question.result.current]).toEqual([false, true]);
    question.rerender({ request: null });
    expect([approval.result.current, question.result.current]).toEqual([false, false]);
    act(() => vi.advanceTimersByTime(2_000));
    expect([approval.result.current, question.result.current]).toEqual([true, false]);
  });

  it('shows a live approval over a live question, because it has the shorter wait', () => {
    const question = sheet('clarification', live);
    const approval = sheet('approval', live);
    act(() => vi.advanceTimersByTime(2_000));
    expect([approval.result.current, question.result.current]).toEqual([true, false]);
  });

  it('waits no longer when the clock steps back during the exit', () => {
    const question = sheet('clarification', live);
    const approval = sheet('approval', live);
    vi.setSystemTime(Date.now() - 60_000);
    act(() => vi.advanceTimersByTime(2_000));
    expect([approval.result.current, question.result.current]).toEqual([true, false]);
  });

  it('never waits when the next request is for the same sheet', () => {
    const approval = sheet('approval', live);
    approval.rerender({ request: null });
    approval.rerender({ request: { request_id: 'l2' } });
    expect(approval.result.current).toBe(true);
  });

  it('opens nothing for a request that left while it was waiting', () => {
    const approval = sheet('approval', live);
    const question = sheet('clarification', live);
    approval.unmount();
    question.rerender({ request: null });
    act(() => vi.advanceTimersByTime(2_000));
    expect(question.result.current).toBe(false);
  });
});
