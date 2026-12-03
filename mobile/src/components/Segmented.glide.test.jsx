import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';

import { state as anim } from '../../tests/mocks/reanimated.js';
import { SURFACE_SPRING } from '../lib/springs';

afterEach(() => {
  cleanup();
  anim.timings.length = 0;
});

const flat = (style) => Object.assign({}, ...[style].flat(Infinity).filter(Boolean));
vi.mock('react-native', () => ({
  View: ({ children, style, accessibilityRole, onLayout, testID }) =>
    React.createElement('div', { role: accessibilityRole, 'data-testid': testID, 'data-style': JSON.stringify(flat(style)), onClick: onLayout ? (e) => e.detail === 9 && onLayout({ nativeEvent: { layout: { width: 304 } } }) : undefined }, children),
  Text: ({ children, style }) => React.createElement('span', { 'data-style': JSON.stringify(flat(style)) }, children),
  Pressable: ({ children, onPress, style, accessibilityRole, accessibilityState, accessibilityLabel }) =>
    React.createElement('button', { type: 'button', role: accessibilityRole, 'aria-checked': accessibilityState?.selected, 'aria-label': accessibilityLabel, onClick: (e) => { e.stopPropagation(); onPress?.(); }, 'data-style': JSON.stringify(flat(typeof style === 'function' ? style({ pressed: false }) : style)) }, children),
}));
vi.mock('../lib/haptics', () => ({ selection: vi.fn() }));
const reduce = { on: false };
vi.mock('../lib/reduceMotion', () => ({ useReduceMotion: () => reduce.on }));
vi.mock('../theme/ThemeContext', () => ({
  useTheme: () => ({ mode: 'light', colors: { fill: '#f2f2f2', raised: '#ffffff', ink: '#000', ink2: '#333', line2: '#ddd' }, fonts: { sans: { regular: 'r', semibold: 's' } }, fontSizes: { md: 14 } }),
}));

const { Segmented, THUMB_STRETCH, nearestIndex, thumbGeometry } = await import('./Segmented');

const OPTIONS = [{ value: 'system', label: 'System' }, { value: 'light', label: 'Light' }, { value: 'dark', label: 'Dark' }];
const layout = () => act(() => { fireEvent.click(screen.getByRole('radiogroup'), { detail: 9 }); });
const style = (el) => JSON.parse(el.getAttribute('data-style'));

describe('Segmented thumb', () => {
  it('measures the track into equal cells and maps a finger to the nearest one', () => {
    const { cell, leftOf } = thumbGeometry(304, 3);
    expect(cell).toBeCloseTo((304 - 8 - 4) / 3, 5);
    expect(leftOf(0)).toBe(4);
    expect(nearestIndex(leftOf(2) + cell / 2, 304, 3)).toBe(2);
    expect(nearestIndex(-50, 304, 3)).toBe(0);
    expect(nearestIndex(999, 304, 3)).toBe(2);
  });

  it('draws one raised thumb under the choice once measured, without flying in, and the cells stop painting their own', () => {
    const { rerender } = render(<Segmented label="Theme" options={OPTIONS} value="light" onChange={() => {}} />);
    expect(screen.queryByTestId('segmented-thumb')).toBeNull();
    layout();
    expect(anim.timings).toEqual([]);
    rerender(<Segmented label="Theme" options={OPTIONS} value="light" onChange={() => {}} />);
    const thumb = screen.getByTestId('segmented-thumb');
    expect(style(thumb).backgroundColor).toBe('#ffffff');
    expect(style(thumb).transform[0].translateX).toBe(thumbGeometry(304, 3).leftOf(1));
    for (const cellEl of screen.getAllByRole('radio')) expect(style(cellEl).backgroundColor).toBe('transparent');
  });

  it('slides the thumb to the new choice on the surface spring', () => {
    const { rerender } = render(<Segmented label="Theme" options={OPTIONS} value="system" onChange={() => {}} />);
    layout();
    rerender(<Segmented label="Theme" options={OPTIONS} value="dark" onChange={() => {}} />);
    const { leftOf } = thumbGeometry(304, 3);
    expect(anim.timings.at(-1)).toEqual({ to: leftOf(2), spring: SURFACE_SPRING });
    expect(THUMB_STRETCH).toBeGreaterThan(0);
    expect(THUMB_STRETCH).toBeLessThanOrEqual(0.08);
  });

  it('jumps under reduce motion', () => {
    reduce.on = true;
    const { rerender } = render(<Segmented label="Theme" options={OPTIONS} value="system" onChange={() => {}} />);
    layout();
    anim.timings.length = 0;
    rerender(<Segmented label="Theme" options={OPTIONS} value="dark" onChange={() => {}} />);
    expect(anim.timings).toEqual([]);
    reduce.on = false;
  });
});

describe('Segmented drag release', () => {
  it('waits for the parent on a real change, and springs back when the drag lands on the current choice', async () => {
    const { Gesture } = await import('react-native-gesture-handler');
    const handlers = {};
    const pan = new Proxy({}, { get: (_, key) => (fn) => { handlers[key] = fn; return pan; } });
    const spy = vi.spyOn(Gesture, 'Pan').mockReturnValue(pan);
    const onChange = vi.fn();
    render(<Segmented label="Theme" options={OPTIONS} value="system" onChange={onChange} />);
    layout();
    anim.timings.length = 0;
    act(() => handlers.onEnd({ x: 290 }));
    expect(onChange).toHaveBeenCalledWith('dark');
    expect(anim.timings).toEqual([]);
    act(() => handlers.onEnd({ x: 10 }));
    expect(anim.timings.at(-1)).toEqual({ to: thumbGeometry(304, 3).leftOf(0), spring: SURFACE_SPRING });
    spy.mockRestore();
  });
});

describe('Segmented stretch arc', () => {
  it('stretches most mid-travel and not at all at either end', async () => {
    const { travelStretch } = await import('./Segmented');
    expect(travelStretch(4, 4, 104)).toBe(0);
    expect(travelStretch(54, 4, 104)).toBeCloseTo(1, 5);
    expect(travelStretch(104, 4, 104)).toBeCloseTo(0, 5);
    expect(travelStretch(30, 30, 30)).toBe(0);
  });
});
