import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';

afterEach(cleanup);

vi.mock('react-native', () => {
  const View = ({ children, onLayout, onResponderGrant, onResponderMove, onResponderRelease, onAccessibilityAction, accessibilityRole, accessibilityValue, accessibilityLabel, style, pointerEvents, ...rest }) => {
    const ref = React.useRef(false);
    React.useEffect(() => { if (onLayout && !ref.current) { ref.current = true; onLayout({ nativeEvent: { layout: { width: 200 } } }); } }, [onLayout]);
    const at = (e) => ({ nativeEvent: { locationX: e.clientX } });
    return React.createElement('div', {
      role: accessibilityRole === 'adjustable' ? 'slider' : undefined,
      'aria-label': accessibilityLabel,
      'aria-valuetext': accessibilityValue?.text,
      'data-style': JSON.stringify(style ?? null),
      onPointerDown: onResponderGrant ? (e) => onResponderGrant(at(e)) : undefined,
      onPointerMove: onResponderMove ? (e) => onResponderMove(at(e)) : undefined,
      onPointerUp: onResponderRelease ? (e) => onResponderRelease(at(e)) : undefined,
      onKeyDown: onAccessibilityAction ? (e) => onAccessibilityAction({ nativeEvent: { actionName: e.key === 'ArrowRight' ? 'increment' : 'decrement' } }) : undefined,
    }, children);
  };
  const Text = ({ children }) => React.createElement('span', null, children);
  const Pressable = ({ children, onPress }) => React.createElement('button', { type: 'button', onClick: onPress }, children);
  return { View, Text, Pressable };
});
const selection = vi.hoisted(() => vi.fn());
vi.mock('../lib/haptics', () => ({ selection, warning: vi.fn(), tap: vi.fn(), success: vi.fn() }));
vi.mock('../theme/ThemeContext', () => ({
  useTheme: () => ({ colors: { ink: '#000', ink3: '#666', fill: '#f2f2f2', accent: '#c90', bgPane: '#1a1a1a' }, shadow: { popover: {} }, fonts: { sans: { regular: 'r', semibold: 's' } }, fontSizes: { sm: 12, md: 15 } }),
}));

import { EffortSlider } from './EffortSlider';

const LEVELS = ['low', 'medium', 'high', 'xhigh', 'max'];

describe('EffortSlider (mobile)', () => {
  it('saves the stop nearest to where the finger lifts and ticks a haptic per stop crossed', () => {
    const onChange = vi.fn();
    render(<EffortSlider value="low" levels={LEVELS} onChange={onChange} />);
    const slider = screen.getByRole('slider');
    fireEvent.pointerDown(slider, { clientX: 10 });
    fireEvent.pointerMove(slider, { clientX: 180 });
    expect(screen.getByText('Max')).toBeTruthy();
    fireEvent.pointerUp(slider, { clientX: 150 });
    expect(onChange).toHaveBeenCalledWith('xhigh');
    expect(selection).toHaveBeenCalled();
  });

  it('steps one level with the accessibility increment and decrement actions', () => {
    const onChange = vi.fn();
    render(<EffortSlider value="high" levels={LEVELS} onChange={onChange} />);
    const slider = screen.getByRole('slider');
    expect(slider.getAttribute('aria-valuetext')).toBe('High');
    fireEvent.keyDown(slider, { key: 'ArrowRight' });
    expect(onChange).toHaveBeenLastCalledWith('xhigh');
    fireEvent.keyDown(slider, { key: 'ArrowLeft' });
    expect(onChange).toHaveBeenLastCalledWith('medium');
  });

  it('names an unset effort Default and offers Use default once a level is set', () => {
    const onChange = vi.fn();
    const { rerender } = render(<EffortSlider value="" levels={LEVELS} onChange={onChange} />);
    expect(screen.getByText('Default')).toBeTruthy();
    expect(screen.getByText('provider decides')).toBeTruthy();
    expect(screen.queryByText('Use default')).toBeNull();
    rerender(<EffortSlider value="max" levels={LEVELS} onChange={onChange} />);
    fireEvent.click(screen.getByText('Use default'));
    expect(onChange).toHaveBeenCalledWith('');
  });

  it('fills the track in the profile accent', () => {
    const { container } = render(<EffortSlider value="medium" levels={LEVELS} accent="#3b82f6" onChange={() => {}} />);
    expect([...container.querySelectorAll('[data-style]')].some((n) => n.getAttribute('data-style').includes('#3b82f6'))).toBe(true);
  });

  it('never jumps from Default to Max on decrement, and starts at the first level on increment', () => {
    const onChange = vi.fn();
    render(<EffortSlider value="" levels={LEVELS} onChange={onChange} />);
    const slider = screen.getByRole('slider');
    fireEvent.keyDown(slider, { key: 'ArrowLeft' });
    expect(onChange).not.toHaveBeenCalled();
    fireEvent.keyDown(slider, { key: 'ArrowRight' });
    expect(onChange).toHaveBeenCalledWith('low');
  });

  it('shows the caption of the level under the finger and draws the thumb in the pane colour', () => {
    const { container } = render(<EffortSlider value="low" levels={LEVELS} captions onChange={() => {}} />);
    expect(screen.getByText('fastest, cheapest')).toBeTruthy();
    const slider = screen.getByRole('slider');
    fireEvent.pointerDown(slider, { clientX: 10 });
    fireEvent.pointerMove(slider, { clientX: 190 });
    expect(screen.getByText('deepest, slowest')).toBeTruthy();
    expect([...container.querySelectorAll('[data-style]')].some((n) => n.getAttribute('data-style').includes('"backgroundColor":"#1a1a1a"') && n.getAttribute('data-style').includes('"width":28'))).toBe(true);
  });

  it('gives the track a 44 pt touch target', () => {
    const { container } = render(<EffortSlider value="low" levels={LEVELS} onChange={() => {}} />);
    expect(screen.getByRole('slider').getAttribute('data-style')).toContain('"height":44');
  });
});
