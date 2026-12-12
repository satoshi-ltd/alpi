import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';

afterEach(cleanup);

vi.mock('../../components/EmptyState', () => ({ EmptyState: ({ title, detail, mark }) => React.createElement('div', {}, mark, `${title}|${detail}`) }));
vi.mock('../../components/QuietMark', () => ({ QuietMark: ({ kind }) => React.createElement('span', { 'data-testid': 'mark', 'data-kind': kind }) }));

import { OutputsEmpty } from './OutputsEmpty';
import { outputsEmptyState } from '../../hooks/useUnifiedOutputs';

describe('OutputsEmpty', () => {
  it('wears Twin done on inbox zero and Twin offline when the only daemon did not answer', () => {
    const { rerender } = render(<OutputsEmpty copy={outputsEmptyState({ hasAdmin: true, paired: true, unreachable: false })} />);
    expect(screen.getByTestId('mark').getAttribute('data-kind')).toBe('notifications');
    rerender(<OutputsEmpty copy={outputsEmptyState({ hasAdmin: true, paired: true, unreachable: true, unreachableCount: 1, connectionCount: 1 })} />);
    expect(screen.getByTestId('mark').getAttribute('data-kind')).toBe('unreachable');
  });

  it('draws no mark for a filter with no match, a partial answer or an unpaired phone', () => {
    const { rerender } = render(<OutputsEmpty copy={{ title: 'No matches', detail: 'Nothing under this filter.' }} />);
    expect(screen.queryByTestId('mark')).toBeNull();
    rerender(<OutputsEmpty copy={outputsEmptyState({ hasAdmin: true, paired: true, unreachable: true, unreachableCount: 1, connectionCount: 3 })} />);
    expect(screen.queryByTestId('mark')).toBeNull();
    rerender(<OutputsEmpty copy={outputsEmptyState({ paired: false })} />);
    expect(screen.queryByTestId('mark')).toBeNull();
  });
});
