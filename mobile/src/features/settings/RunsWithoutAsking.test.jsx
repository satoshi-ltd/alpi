import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';

const h = vi.hoisted(() => ({ call: vi.fn(), toast: vi.fn(), endpoint: { id: 'c1' }, listeners: new Set() }));

vi.mock('react-native', () => ({ AppState: { addEventListener: () => ({ remove: () => {} }), currentState: 'active' } }));
vi.mock('../../theme/ThemeContext', () => ({ useTheme: () => ({ isDark: false }) }));
vi.mock('../../lib/EndpointContext', () => ({ useEndpoint: () => ({ call: h.call, endpoint: h.endpoint }) }));
vi.mock('../../hooks/useEvents', () => ({
  useEventEffect: (kinds, fn) => {
    React.useEffect(() => {
      const listener = (ev) => { if (kinds.includes(ev.event)) fn(ev); };
      h.listeners.add(listener);
      return () => h.listeners.delete(listener);
    });
  },
}));
vi.mock('../../components/Toast', () => ({ useToast: () => h.toast }));
vi.mock('../../components/Row', () => ({
  Row: ({ label, helper, value }) => React.createElement('div', {}, React.createElement('b', {}, label), React.createElement('i', {}, helper), value),
  RowGroup: ({ children }) => React.createElement('div', {}, children),
  SectionHeader: ({ children }) => React.createElement('h2', {}, children),
}));
vi.mock('../../components/Button', () => ({ Button: ({ accessibilityLabel, onPress, disabled }) => React.createElement('button', { type: 'button', onClick: onPress, disabled, 'aria-label': accessibilityLabel }) }));

import { _resetDaemonDataCache } from '../../hooks/useDaemonData';
import { RunsWithoutAsking } from './RunsWithoutAsking';

const ENTRIES = [{ entry: 'recursive rm', covers: 'kind', until_restart: true }, { entry: 'sudo apt *', covers: 'command', until_restart: false }];
const settle = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });

beforeEach(() => {
  _resetDaemonDataCache();
  h.listeners.clear();
  h.toast.mockReset();
  h.call = vi.fn();
});
afterEach(cleanup);

describe('RunsWithoutAsking', () => {
  it('lists what runs without asking and takes one back', async () => {
    let entries = ENTRIES;
    h.call.mockImplementation(async (method, params) => {
      if (method === 'host.approval.ask_again') { entries = entries.filter((row) => row.entry !== params.entry); return { ok: true, removed: true }; }
      return { entries };
    });
    render(<RunsWithoutAsking profile="doc" />);
    await settle();
    expect(screen.getByText('Runs without asking')).toBeTruthy();
    expect(screen.getByText('until alpi restarts')).toBeTruthy();
    expect(screen.getByText('commands that match')).toBeTruthy();
    await act(async () => { fireEvent.click(screen.getByLabelText('Ask again before recursive rm')); });
    await settle();
    expect(h.call).toHaveBeenCalledWith('host.approval.ask_again', { profile: 'doc', entry: 'recursive rm' });
    expect(screen.queryByText('recursive rm')).toBeNull();
    expect(screen.getByText('sudo apt *')).toBeTruthy();
  });

  it.each([
    ['the list is empty', async () => ({ entries: [] })],
    ['the daemon is older', async () => { throw Object.assign(new Error('method-not-found'), { code: -32601 }); }],
    ['the connection may not read it', async () => { throw Object.assign(new Error('forbidden'), { code: -32001 }); }],
  ])('is absent when %s', async (_name, answer) => {
    h.call.mockImplementation(answer);
    const { container } = render(<RunsWithoutAsking profile="doc" />);
    await settle();
    expect(h.call).toHaveBeenCalled();
    expect(container.textContent).toBe('');
  });

  it('keeps the entry and says why when it cannot be taken back', async () => {
    h.call.mockImplementation(async (method) => { if (method === 'host.approval.ask_again') throw new Error('offline'); return { entries: ENTRIES }; });
    render(<RunsWithoutAsking profile="doc" />);
    await settle();
    await act(async () => { fireEvent.click(screen.getByLabelText('Ask again before recursive rm')); });
    await settle();
    expect(screen.getByText('recursive rm')).toBeTruthy();
    expect(h.toast).toHaveBeenCalledWith(expect.objectContaining({ title: 'Couldn’t change recursive rm' }));
  });

  it('reads the list again when the daemon says this profile changed', async () => {
    h.call.mockResolvedValue({ entries: [] });
    render(<RunsWithoutAsking profile="doc" />);
    await settle();
    h.call.mockResolvedValue({ entries: ENTRIES });
    const send = (profile) => act(async () => { for (const fn of [...h.listeners]) fn({ event: 'config_changed', data: { profile, scope: 'tools' } }); });
    await send('other');
    await settle();
    expect(screen.queryByText('recursive rm')).toBeNull();
    await send('doc');
    await settle();
    expect(screen.getByText('recursive rm')).toBeTruthy();
  });
});
