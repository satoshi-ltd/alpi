import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, renderHook } from '@testing-library/react';

const h = vi.hoisted(() => ({ handlers: [], invalidate: vi.fn(), refresh: vi.fn() }));

vi.mock('react-native', () => ({ AppState: { addEventListener: () => ({ remove() {} }), currentState: 'active' } }));
vi.mock('./useEvents', () => ({ useEventEffect: (kinds, fn) => { h.handlers.push([kinds, fn]); } }));

import { useRefreshOnConfigChange } from './useDaemonData';

afterEach(() => {
  cleanup();
  h.handlers.length = 0;
  h.invalidate.mockReset();
  h.refresh.mockReset();
});

describe('tools and skills follow config_changed', () => {
  it('invalidates on its own profile only, so a read in flight before the write is not reused', () => {
    renderHook(() => useRefreshOnConfigChange({ invalidate: h.invalidate, refresh: h.refresh }, 'scout'));
    const [kinds, fn] = h.handlers.at(-1);
    expect(kinds).toEqual(['config_changed']);
    fn({ event: 'config_changed', data: { profile: 'other' } });
    expect(h.invalidate).not.toHaveBeenCalled();
    fn({ event: 'config_changed', data: { profile: 'scout' } });
    expect(h.invalidate).toHaveBeenCalledTimes(1);
    expect(h.refresh).not.toHaveBeenCalled();
  });
});
