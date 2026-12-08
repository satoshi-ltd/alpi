import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render } from '@testing-library/react';

const h = vi.hoisted(() => ({ rows: [] }));

vi.mock('react-native', () => ({
  ScrollView: ({ children }) => React.createElement('div', {}, children),
  View: ({ children }) => React.createElement('div', {}, children),
}));
vi.mock('../../theme/tokens', () => ({ space: {} }));
vi.mock('../../components/Row', () => ({
  Row: () => null,
  RowGroup: ({ children }) => React.createElement('div', {}, children),
  RowSeparator: () => null,
  SectionHeader: () => null,
}));
vi.mock('../../components/PanelRow', () => ({ PanelRow: (props) => { h.rows.push(props); return null; } }));
vi.mock('../../hooks/useDaemonData', () => ({
  useTools: () => ({ data: { tools: [
    { name: 'browser', category: 'Web', denied: true, denied_by: ['browser'], switchable: true },
    { name: 'web_search', category: 'Web', denied: true, denied_by: ['web_*'], switchable: false },
    { name: 'web_fetch', category: 'Web', denied: false, denied_by: [], switchable: true },
  ] } }),
}));
vi.mock('../../hooks/usePullRefresh', () => ({ usePullRefresh: () => ({}) }));
vi.mock('../../theme/ThemeContext', () => ({ useTheme: () => ({ colors: {} }) }));
vi.mock('../../components/LoadFailed', () => ({ LoadFailed: () => null }));
vi.mock('../../hooks/useSkeleton', () => ({ useSkeleton: () => false }));
vi.mock('../../hooks/useReveal', () => ({ useReveal: () => true }));
vi.mock('../../components/FadeIn', () => ({ FadeIn: ({ children }) => React.createElement('div', {}, children) }));
vi.mock('../../components/ListSkeleton', () => ({ ListSkeleton: () => null }));
vi.mock('../../components/PullRefresh', () => ({ PullRefresh: () => null }));

import { ToolsList } from './ToolsList';

afterEach(() => {
  cleanup();
  h.rows.length = 0;
});

describe('tools list words', () => {
  it('marks a tool turned off as off and one a pattern denies as denied, both dimmed', () => {
    render(<ToolsList profile="scout" onOpen={() => {}} />);
    const meta = Object.fromEntries(h.rows.map((r) => [r.title, [r.meta, r.off]]));
    expect(meta).toEqual({ browser: ['off', true], web_search: ['denied', true], web_fetch: [null, false] });
  });
});
