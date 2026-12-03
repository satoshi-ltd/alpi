import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render } from '@testing-library/react';

import { state as anim } from '../../tests/mocks/reanimated.js';
import { SURFACE_SPRING, POP_SPRING } from '../lib/springs';

afterEach(() => {
  cleanup();
  anim.hold = false;
  anim.pending.length = 0;
  anim.timings.length = 0;
});

vi.mock('react-native', () => ({
  View: ({ children, style, testID, ...p }) => React.createElement('div', { 'data-testid': testID, 'data-morph': p['data-morph'], 'data-style': JSON.stringify(style) }, children),
}));
vi.mock('../theme/ThemeContext', () => ({ useTheme: () => ({ colors: { ink2: '#333' } }) }));
const reduce = { on: false };
vi.mock('../lib/reduceMotion', () => ({ useReduceMotion: () => reduce.on }));

const { MorphIcon } = await import('./MorphIcon');
const { Icon } = await import('./Icon');
const { finishTimings } = await import('../../tests/mocks/reanimated.js');

const shapes = (root) => [...root.querySelectorAll('path, rect, circle, line')].map((el) => el.outerHTML);

describe('MorphIcon (phone)', () => {
  it.each([['copy'], ['sun-moon'], ['arrow-up']])('draws exactly the shipped %s glyph at rest', (name) => {
    const a = render(<MorphIcon name={name} />).container;
    const b = render(<Icon name={name} />).container;
    expect(shapes(a)).toEqual(shapes(b));
  });

  it('draws the check in while the sheets leave, then settles on the shipped check', () => {
    anim.hold = true;
    const { container, rerender } = render(<MorphIcon name="copy" size="xs" />);
    rerender(<MorphIcon name="check" size="xs" />);
    const morph = container.querySelector('[data-morph]');
    expect(morph.getAttribute('data-morph')).toBe('copy>check');
    const check = container.querySelector('path[d="M20 6 9 17l-5-5"]');
    expect(check.getAttribute('stroke-dasharray')).toBe('22.63');
    expect(anim.timings.at(-1).spring).toEqual(SURFACE_SPRING);
    React.act(() => finishTimings());
    expect(container.querySelector('[data-morph]')).toBeNull();
    expect(shapes(container)).toEqual(shapes(render(<Icon name="check" size="xs" />).container));
  });

  it('folds send into stop on the pop spring', () => {
    anim.hold = true;
    const { container, rerender } = render(<MorphIcon name="arrow-up" />);
    rerender(<MorphIcon name="square" />);
    expect(container.querySelector('[data-morph]').getAttribute('data-morph')).toBe('arrow-up>square');
    expect(anim.timings.at(-1).spring).toEqual(POP_SPRING);
  });

  it('turns the spinner instead of drawing a still arc', () => {
    const { container } = render(<MorphIcon name="spinner" />);
    expect(container.querySelector('[data-testid="icon-spin"]')).not.toBeNull();
    expect(container.querySelector('circle')).not.toBeNull();
  });

  it('keeps the swap under reduce motion', () => {
    reduce.on = true;
    const { container, rerender } = render(<MorphIcon name="sun" />);
    rerender(<MorphIcon name="moon" />);
    expect(container.querySelector('[data-morph]')).toBeNull();
    reduce.on = false;
  });
});
