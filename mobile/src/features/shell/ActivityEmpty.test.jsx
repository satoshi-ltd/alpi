import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';

afterEach(cleanup);

vi.mock('react-native', () => ({
  View: ({ children }) => React.createElement('div', {}, children),
  Text: ({ children }) => React.createElement('span', {}, children),
  ScrollView: ({ children }) => React.createElement('div', {}, children),
}));
vi.mock('../../components/EmptyState', () => ({
  EmptyState: ({ title, mark }) => React.createElement('div', {}, mark, title),
}));
vi.mock('../../components/QuietMark', () => ({
  QuietMark: ({ kind }) => React.createElement('span', { 'data-testid': 'mark', 'data-kind': kind }),
}));
vi.mock('../../components/Pressable', () => ({ Pressable: () => null }));
vi.mock('../../components/Eyebrow', () => ({ Eyebrow: () => null }));
vi.mock('../../components/Expand', () => ({ Expand: () => null }));
vi.mock('../../components/Fold', () => ({ Fold: () => null }));
vi.mock('../../components/Icon', () => ({ Icon: () => null }));
vi.mock('../../components/PullRefresh', () => ({ PullRefresh: () => null }));
vi.mock('../../hooks/useDaemonData', () => ({ useProfileSummaries: () => ({ data: null }) }));
vi.mock('../../hooks/useActivity', () => ({ recentlyFailed: () => [], toEpochSeconds: () => 0 }));
vi.mock('../../lib/appActive', () => ({ useScreenInterval: () => {} }));
vi.mock('../../theme/ThemeContext', () => ({ useTheme: () => ({ colors: {}, fonts: { sans: {}, mono: 'm' }, fontSizes: {} }) }));

import { ActivityEmpty } from './ActivityList';

describe('ActivityEmpty', () => {
  it('shows Twin idle when nothing is running', () => {
    render(<ActivityEmpty unsupported={false} />);
    expect(screen.getByText('Nothing running')).toBeTruthy();
    expect(screen.getByTestId('mark').getAttribute('data-kind')).toBe('activity');
  });

  it('draws no mark when the daemon is too old to say', () => {
    render(<ActivityEmpty unsupported />);
    expect(screen.getByText('Activity needs a newer daemon')).toBeTruthy();
    expect(screen.queryByTestId('mark')).toBeNull();
  });
});
