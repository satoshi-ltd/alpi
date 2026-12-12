import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render } from '@testing-library/react';

afterEach(cleanup);

vi.mock('./Fold', () => ({
  Fold: ({ shape, color, size, state }) => React.createElement('span', { 'data-testid': 'mark', 'data-shape': shape, 'data-color': color, 'data-size': size, 'data-state': state }),
}));

import { MARK_SIZES } from '../../../common/agentMarks.mjs';
import { QUIET } from '../../../common/quietMarks.mjs';
import { QuietMark } from './QuietMark';

describe('QuietMark', () => {
  it.each(Object.keys(QUIET).filter((kind) => !QUIET[kind].own))('draws Twin %s at hero size', (kind) => {
    const { getByTestId } = render(<QuietMark kind={kind} />);
    const mark = getByTestId('mark');
    expect(mark.getAttribute('data-shape')).toBe('twin');
    expect(mark.getAttribute('data-state')).toBe(QUIET[kind].state);
    expect(mark.getAttribute('data-size')).toBe(String(MARK_SIZES.hero));
  });

  it('draws the owner\'s own mark on the page that belongs to it', () => {
    const { getByTestId } = render(<QuietMark kind="schedule" owner={{ shape: 'arch', accent: '#f05940' }} />);
    const mark = getByTestId('mark');
    expect(mark.getAttribute('data-shape')).toBe('arch');
    expect(mark.getAttribute('data-color')).toBe('#f05940');
    expect(mark.getAttribute('data-state')).toBe('idle');
  });
});
