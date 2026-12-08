import { describe, expect, it, vi } from 'vitest';

vi.mock('react-native', () => ({ ScrollView: () => null, View: () => null }));
vi.mock('../../theme/tokens', () => ({ space: {} }));
vi.mock('../../components/Row', () => ({ Row: () => null, RowGroup: () => null, RowSeparator: () => null, SectionHeader: () => null }));
vi.mock('../../components/PanelRow', () => ({ PanelRow: () => null }));
vi.mock('../../hooks/useDaemonData', () => ({ useTools: () => ({}) }));
vi.mock('../../hooks/usePullRefresh', () => ({ usePullRefresh: () => ({}) }));
vi.mock('../../theme/ThemeContext', () => ({ useTheme: () => ({ colors: {} }) }));
vi.mock('../../components/LoadFailed', () => ({ LoadFailed: () => null }));
vi.mock('../../hooks/useSkeleton', () => ({ useSkeleton: () => false }));
vi.mock('../../hooks/useReveal', () => ({ useReveal: () => true }));
vi.mock('../../components/FadeIn', () => ({ FadeIn: () => null }));
vi.mock('../../components/ListSkeleton', () => ({ ListSkeleton: () => null }));
vi.mock('../../components/PullRefresh', () => ({ PullRefresh: () => null }));

import { groupTools } from './ToolsList';

describe('tool category order', () => {
  it("puts the daemon's Knowledge category in its place, not after the known ones", () => {
    const { cats } = groupTools([
      { name: 'web_fetch', category: 'Web' },
      { name: 'knowledge', category: 'Knowledge' },
      { name: 'read_file', category: 'Filesystem' },
      { name: 'odd', category: 'Zzz' },
    ]);
    expect(cats).toEqual(['Filesystem', 'Knowledge', 'Web', 'Zzz']);
  });
});

describe('tool row words', () => {
  it('reads off for a tool turned off and denied for one a pattern denies', async () => {
    const { toolSwitch } = await import('../../../../common/toolSwitchRules.mjs');
    expect(toolSwitch({ name: 'browser', denied: true, denied_by: ['browser'], switchable: true }).word).toBe('off');
    expect(toolSwitch({ name: 'web_fetch', denied: true, denied_by: ['web_*'], switchable: false }).word).toBe('denied');
    expect(toolSwitch({ name: 'read_file', denied: true }).word).toBe('denied');
    expect(toolSwitch({ name: 'read_file', denied: false }).word).toBe(null);
  });
});
