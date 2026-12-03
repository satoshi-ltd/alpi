import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render } from '@testing-library/react';

import { state as anim, finishTimings } from '../../tests/mocks/reanimated.js';
import { SURFACE_SPRING } from '../lib/springs';

vi.mock('react-native', () => ({
  View: ({ children, testID }) => React.createElement('div', { 'data-testid': testID }, children),
  Text: ({ children }) => React.createElement('span', {}, children),
}));
const reduce = { on: false };
vi.mock('../lib/reduceMotion', () => ({ useReduceMotion: () => reduce.on }));

const { Swap, swapDir, SWAP_DRIFT, SWAP_FROM } = await import('./Swap');

afterEach(() => {
  cleanup();
  anim.hold = false;
  anim.pending.length = 0;
  anim.timings.length = 0;
});

describe('Swap (phone)', () => {
  it('renders the value bare at rest, so layouts and tests see no wrapper', () => {
    const { container } = render(<Swap k="online"><i data-v="online" /></Swap>);
    expect(container.innerHTML).toBe('<i data-v="online"></i>');
  });

  it('crosses the old value out and the new one in on the surface spring, then settles bare', () => {
    anim.hold = true;
    const { container, getByTestId, rerender } = render(<Swap k="connecting"><i data-v="connecting" /></Swap>);
    rerender(<Swap k="online"><i data-v="online" /></Swap>);
    expect(getByTestId('swap-out').innerHTML).toContain('connecting');
    expect(getByTestId('swap-in').innerHTML).toContain('online');
    expect(anim.timings.at(-1)).toEqual({ to: 1, spring: SURFACE_SPRING });
    act(() => finishTimings());
    expect(container.innerHTML).toBe('<i data-v="online"></i>');
  });

  it('drifts a few points and never grows past its size', () => {
    expect(SWAP_DRIFT).toBeLessThanOrEqual(4);
    expect(SWAP_FROM).toBeLessThanOrEqual(1);
    expect(swapDir(4, 2)).toBe(-1);
  });

  it('keeps the cut under reduce motion', () => {
    reduce.on = true;
    const { queryByTestId, rerender } = render(<Swap k="a"><i /></Swap>);
    rerender(<Swap k="b"><i /></Swap>);
    expect(queryByTestId('swap')).toBeNull();
    reduce.on = false;
  });
});
