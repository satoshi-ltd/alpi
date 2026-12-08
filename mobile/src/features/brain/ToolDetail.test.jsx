import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render } from '@testing-library/react';

const h = vi.hoisted(() => ({ heads: [], buttons: [], dialogs: [], calls: [], tools: null }));

vi.mock('react-native', () => {
  const View = ({ children }) => React.createElement('div', {}, children);
  const Text = ({ children }) => React.createElement('span', {}, children);
  const ScrollView = ({ children }) => React.createElement('div', {}, children);
  return { View, Text, ScrollView };
});
vi.mock('../../components/DeadEnd', () => ({ DeadEnd: () => null }));
vi.mock('../../components/Pill', () => ({ Pill: ({ children }) => React.createElement('span', {}, children) }));
vi.mock('../../components/Eyebrow', () => ({ Eyebrow: ({ children }) => React.createElement('span', {}, children) }));
vi.mock('../../components/ScreenHeader', () => ({ ScreenHeader: () => null }));
vi.mock('../profile/PanelHeader', () => ({ PanelHeader: () => null }));
vi.mock('../../components/Busy', () => ({ Busy: () => null }));
vi.mock('../../components/SubtitleSkeleton', () => ({ SubtitleSkeleton: () => null }));
vi.mock('../../components/FactTable', () => ({ FactTable: () => null }));
vi.mock('../../components/Button', () => ({ Button: (props) => { h.buttons.push(props); return null; } }));
vi.mock('../../components/ConfirmDialog', () => ({ ConfirmDialog: (props) => { h.dialogs.push(props); return null; } }));
vi.mock('../../components/Toast', () => ({ useToast: () => () => {} }));
vi.mock('../../lib/EndpointContext', () => ({ useEndpoint: () => ({ call: (m, p) => { h.calls.push([m, p]); return Promise.resolve({}); } }) }));
vi.mock('../../components/DetailHead', () => ({ DetailHead: (props) => { h.heads.push(props); return null; } }));
vi.mock('../../hooks/useBusyVisible', () => ({ useBusyVisible: () => false }));
vi.mock('../../hooks/useDaemonData', () => ({
  useTools: () => ({ data: { tools: h.tools ?? [{ name: 'web_fetch', category: 'Web', description: 'Fetches a page.', parameters: {} }] }, loading: false, refresh: () => {} }),
}));
vi.mock('../../theme/ThemeContext', () => ({
  useTheme: () => ({ colors: {}, fonts: { sans: { regular: 'r', medium: 'm' }, mono: { regular: 'mono', medium: 'mono' } }, fontSizes: { sm: 13, md: 15 } }),
}));

import { ToolDetail } from './ToolDetail';

afterEach(() => {
  cleanup();
  h.heads.length = 0;
  h.buttons.length = 0;
  h.dialogs.length = 0;
  h.calls.length = 0;
  h.tools = null;
});

describe('tool detail', () => {
  it('shows and copies the real tool name, not a made-up category path', () => {
    render(<ToolDetail profile="scout" name="web_fetch" />);
    expect(h.heads.at(-1)).toMatchObject({ title: 'web_fetch', id: 'web_fetch' });
  });
});

describe('tool switch', () => {
  it('offers no switch when the daemon does not say it can be switched', () => {
    render(<ToolDetail profile="scout" name="web_fetch" />);
    expect(h.buttons).toEqual([]);
  });

  it('turns a tool off from the wide button and says off once it is', async () => {
    h.tools = [{ name: 'web_fetch', category: 'Web', description: 'Fetches.', parameters: {}, denied: false, denied_by: [], switchable: true }];
    render(<ToolDetail profile="scout" name="web_fetch" />);
    expect(h.buttons.at(-1).title).toBe('Disable');
    await h.buttons.at(-1).onPress();
    expect(h.calls).toContainEqual(['host.tools.set_denied', { profile: 'scout', name: 'web_fetch', denied: true }]);

    cleanup();
    h.tools = [{ name: 'web_fetch', category: 'Web', description: 'Fetches.', parameters: {}, denied: true, denied_by: ['web_fetch'], switchable: true }];
    render(<ToolDetail profile="scout" name="web_fetch" />);
    expect(h.heads.at(-1).state).toBe('off');
    expect(h.buttons.at(-1).title).toBe('Enable');
  });

  it('asks before a risky change and shows a pattern deny read-only', () => {
    h.tools = [
      { name: 'ask_user', category: 'Comms', description: 'Asks.', parameters: {}, denied: false, denied_by: [], switchable: true },
      { name: 'web_search', category: 'Web', description: 'Searches.', parameters: {}, denied: true, denied_by: ['web_*'], switchable: false },
    ];
    render(<ToolDetail profile="scout" name="ask_user" />);
    h.buttons.at(-1).onPress();
    expect(h.calls).toEqual([]);

    cleanup();
    h.buttons.length = 0;
    render(<ToolDetail profile="scout" name="web_search" />);
    expect(h.heads.at(-1).state).toBe('denied');
    expect(h.buttons).toEqual([]);
  });
});

