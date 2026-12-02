import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, renderHook, waitFor } from '@testing-library/react';

vi.mock('./useEvents', () => ({ useEventEffect: () => {} }));
vi.mock('../theme/ThemeContext', () => ({ useTheme: () => ({ colors: { accent: '#14110c' } }) }));
vi.mock('../lib/profileReady', () => ({ profileEmptyState: () => 'ready' }));

import { EndpointContext } from '../lib/EndpointContext';
import { markProfileRead, resetReadState } from '../lib/readState';
import { _resetDaemonDataCache } from './useDaemonData';
import { useInbox } from './useInbox';

afterEach(cleanup);
beforeEach(() => {
  _resetDaemonDataCache();
  resetReadState();
});

describe('useInbox and the per-device read state', () => {
  it('clears the unread dot when the profile is marked read, without asking the daemon again', async () => {
    const call = vi.fn(async (method) => {
      if (method === 'host.profile.summaries') return { profiles: [{ name: 'doc', latest_session: { updated_at: 500 } }] };
      return { workgroups: [] };
    });
    const endpoint = { id: 'c1', name: 'home' };
    const wrapper = ({ children }) => <EndpointContext.Provider value={{ endpoint, call }}>{children}</EndpointContext.Provider>;
    const { result } = renderHook(() => useInbox(), { wrapper });

    await waitFor(() => expect(result.current.items).toHaveLength(1));
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.items[0].unread).toBe(true);
    const asked = call.mock.calls.length;

    act(() => markProfileRead('c1', 'doc', 500));

    expect(result.current.items[0].unread).toBe(false);
    expect(call.mock.calls.length).toBe(asked);
  });
});
