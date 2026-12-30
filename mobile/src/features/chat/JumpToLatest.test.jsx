import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, act, fireEvent, render, renderHook, screen } from '@testing-library/react';

afterEach(cleanup);

vi.mock('react-native', () => {
  const R = require('react');
  return {
    Pressable: ({ children, onPress, accessibilityLabel, accessibilityRole }) => R.createElement('button', { 'aria-label': accessibilityLabel, role: accessibilityRole, onClick: onPress }, typeof children === 'function' ? children({ pressed: false }) : children),
    Text: ({ children }) => R.createElement('span', null, children),
  };
});
vi.mock('../../components/Icon', () => ({ Icon: ({ name }) => React.createElement('i', { 'data-icon': name }) }));
vi.mock('../../theme/ThemeContext', () => ({
  useTheme: () => ({ colors: { ink2: '#222', bgPane: '#fff', line2: '#ddd', selected: '#eee' }, fonts: { sans: { medium: 'm' } }, fontSizes: { sm: 12 }, shadow: { base: {} } }),
}));

import { useHistoryScroll, JumpToLatest } from './JumpToLatest';

describe('JumpToLatest', () => {
  it('stays hidden near the tail and jumps when far from it', () => {
    const onPress = vi.fn();
    const { rerender } = render(<JumpToLatest visible={false} onPress={onPress} />);
    expect(screen.queryByRole('button')).toBeNull();
    rerender(<JumpToLatest visible onPress={onPress} />);
    fireEvent.click(screen.getByRole('button', { name: 'Jump to latest' }));
    expect(onPress).toHaveBeenCalledTimes(1);
  });
});

it('uses the viewport with hysteresis and only hides the mark after a drag', () => {
  const change = vi.fn();
  const { result } = renderHook(() => useHistoryScroll(change));
  const scroll = (y) => act(() => result.current.events.onScroll({ nativeEvent: { contentOffset: { y }, layoutMeasurement: { height: 230 } } }));
  expect(result.current.events.maintainVisibleContentPosition).toBeUndefined();
  scroll(300);
  expect(result.current.visible).toBe(false);
  expect(change).not.toHaveBeenCalled();
  act(() => result.current.events.onScrollBeginDrag());
  scroll(64);
  expect(result.current.events.maintainVisibleContentPosition).toEqual({ minIndexForVisible: 1 });
  scroll(229);
  expect(change).toHaveBeenCalledExactlyOnceWith(true);
  expect(result.current.visible).toBe(false);
  scroll(230);
  expect(result.current.visible).toBe(true);
  scroll(130);
  expect(result.current.visible).toBe(true);
  act(() => result.current.events.onLayout({ nativeEvent: { layout: { height: 400 } } }));
  expect(result.current.visible).toBe(false);
  scroll(12);
  expect(result.current.events.maintainVisibleContentPosition).toBeUndefined();
  expect(change).toHaveBeenLastCalledWith(false);
});

it('follows a quick flick into history and recalculates on inset changes', () => {
  const change = vi.fn();
  const { result, rerender } = renderHook((inset) => useHistoryScroll(change, inset), { initialProps: 82 });
  const event = (y) => ({ nativeEvent: { contentOffset: { y }, layoutMeasurement: { height: 460 } } });
  act(() => {
    const { events } = result.current;
    events.onScrollBeginDrag();
    events.onScrollEndDrag(event(40));
    events.onMomentumScrollBegin();
    events.onMomentumScrollEnd(event(200));
  });
  expect(change).toHaveBeenCalledExactlyOnceWith(true);
  rerender(48);
  act(() => result.current.events.onScroll(event(400)));
  expect(result.current.visible).toBe(false);
  rerender(82);
  expect(result.current.visible).toBe(true);
  act(() => result.current.events.onScroll(event(12)));
  expect(change).toHaveBeenLastCalledWith(false);
});

it('offers a return after jumping to a workgroup task without dragging', () => {
  const { result } = renderHook(() => useHistoryScroll());
  expect(result.current.events.maintainVisibleContentPosition).toBeUndefined();
  act(() => {
    result.current.events.onScroll({ nativeEvent: { contentOffset: { y: 120 }, layoutMeasurement: { height: 100 } } });
  });
  expect(result.current.events.maintainVisibleContentPosition).toEqual({ minIndexForVisible: 0 });
  expect(result.current.visible).toBe(true);
});
