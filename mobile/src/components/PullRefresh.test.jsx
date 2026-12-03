import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render, screen } from '@testing-library/react';

const h = vi.hoisted(() => ({ os: 'ios', reduce: false, controls: [], selection: vi.fn() }));

vi.mock('react-native', () => ({
  Platform: { get OS() { return h.os; } },
  View: ({ children, testID, style }) => React.createElement('div', { 'data-testid': testID, 'data-style': JSON.stringify(style ?? null) }, children),
  RefreshControl: (props) => {
    h.controls.push(props);
    return React.createElement('i', { 'data-testid': 'refresh-control', 'data-refreshing': String(props.refreshing) }, props.children);
  },
}));
vi.mock('../lib/haptics', () => ({ selection: h.selection }));
vi.mock('../lib/reduceMotion', () => ({ useReduceMotion: () => h.reduce }));
vi.mock('../theme/ThemeContext', () => ({ useTheme: () => ({ colors: { ink: '#141414', bgPane: '#ffffff' } }) }));
vi.mock('./Fold', () => ({
  Fold: ({ shape, state, still, color }) => React.createElement('span', { 'data-testid': 'twin', 'data-shape': shape, 'data-state': state, 'data-still': String(!!still), 'data-color': color ?? '' }),
}));

import { state } from '../../tests/mocks/reanimated.js';
import { SURFACE_SPRING } from '../lib/springs';
import { PULL_DONE_MS, PULL_STRETCH, PullRefresh } from './PullRefresh';

const last = () => h.controls[h.controls.length - 1];
const twin = () => screen.getByTestId('twin');

beforeEach(() => {
  h.os = 'ios';
  h.reduce = false;
  h.controls.length = 0;
  state.timings.length = 0;
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe('pull to refresh on iOS', () => {
  it('keeps the system trigger with an invisible wheel and draws Twin in the theme’s ink instead', () => {
    const onRefresh = vi.fn();
    render(<PullRefresh refreshing={false} onRefresh={onRefresh} />);
    expect(last()).toMatchObject({ tintColor: 'transparent', refreshing: false });
    h.selection.mockClear();
    last().onRefresh();
    expect(h.selection).toHaveBeenCalledTimes(1);
    expect(onRefresh).toHaveBeenCalledTimes(1);
    expect(twin().getAttribute('data-shape')).toBe('twin');
    expect(twin().getAttribute('data-color')).toBe('');
    expect(twin().getAttribute('data-state')).toBe('idle');
  });

  it('stretches past the threshold, works while refreshing and smiles for a beat once the rows land', () => {
    vi.useFakeTimers();
    const { rerender } = render(<PullRefresh refreshing={false} onRefresh={() => {}} />);
    rerender(<PullRefresh refreshing onRefresh={() => {}} />);
    expect(twin().getAttribute('data-state')).toBe('working');
    expect(state.timings.some((t) => t.to === PULL_STRETCH && t.spring === SURFACE_SPRING)).toBe(true);
    expect(PULL_STRETCH).toBeLessThanOrEqual(1.08);
    rerender(<PullRefresh refreshing={false} onRefresh={() => {}} />);
    expect(twin().getAttribute('data-state')).toBe('done');
    expect(last().refreshing).toBe(true);
    act(() => { vi.advanceTimersByTime(PULL_DONE_MS); });
    expect(last().refreshing).toBe(false);
    expect(twin().getAttribute('data-state')).toBe('idle');
  });

  it('shows the still working pose under reduce motion, without the stretch', () => {
    h.reduce = true;
    const { rerender } = render(<PullRefresh refreshing={false} onRefresh={() => {}} />);
    rerender(<PullRefresh refreshing onRefresh={() => {}} />);
    expect(twin().getAttribute('data-state')).toBe('working');
    expect(twin().getAttribute('data-still')).toBe('true');
    expect(state.timings.some((t) => t.to === PULL_STRETCH)).toBe(false);
  });

  it('keeps Twin mounted across every phase, so the scroll view never takes it for its content', () => {
    vi.useFakeTimers();
    const { rerender } = render(<PullRefresh refreshing={false} onRefresh={() => {}} />);
    const node = screen.getByTestId('pull-twin');
    rerender(<PullRefresh refreshing onRefresh={() => {}} />);
    rerender(<PullRefresh refreshing={false} onRefresh={() => {}} />);
    act(() => { vi.advanceTimersByTime(PULL_DONE_MS); });
    expect(screen.getByTestId('pull-twin')).toBe(node);
  });
});

describe('where Twin sits in the iOS scroll view', () => {
  it('adds nothing to the content bounds: a zero-height box at the top, Twin drawn in the gap above it', () => {
    render(<PullRefresh refreshing={false} onRefresh={() => {}} />);
    const box = JSON.parse(screen.getByTestId('pull-twin').getAttribute('data-style'));
    expect(box).toMatchObject({ position: 'absolute', top: 0, height: 0 });
    const gap = JSON.parse(screen.getByTestId('pull-gap').getAttribute('data-style'));
    expect(gap).toMatchObject({ position: 'absolute', bottom: 0, height: 60 });
  });
});

describe('pull to refresh on Android', () => {
  it('keeps the platform spinner in ink, wrapping the scroll view it is given', () => {
    h.os = 'android';
    render(<PullRefresh refreshing onRefresh={() => {}}><b data-testid="scroller" /></PullRefresh>);
    expect(last()).toMatchObject({ colors: ['#141414'], progressBackgroundColor: '#ffffff', refreshing: true });
    expect(screen.getByTestId('refresh-control').contains(screen.getByTestId('scroller'))).toBe(true);
    expect(screen.queryByTestId('twin')).toBeNull();
  });
});

describe('every pull-to-refresh surface', () => {
  it('goes through PullRefresh, never a bare RefreshControl', async () => {
    const { readFileSync, readdirSync, statSync } = await import('node:fs');
    const { join, relative } = await import('node:path');
    const root = join(import.meta.dirname, '..', '..');
    const walk = (dir) => readdirSync(dir).flatMap((name) => {
      const path = join(dir, name);
      if (statSync(path).isDirectory()) return walk(path);
      return /\.jsx?$/.test(name) && !/\.test\./.test(name) ? [path] : [];
    });
    const files = [...walk(join(root, 'src')), ...walk(join(root, 'app'))];
    const bare = files.filter((f) => !f.endsWith('PullRefresh.jsx') && /<RefreshControl\b/.test(readFileSync(f, 'utf8'))).map((f) => relative(root, f));
    const users = files.filter((f) => /<PullRefresh\b/.test(readFileSync(f, 'utf8')));
    expect(bare).toEqual([]);
    expect(users.length).toBeGreaterThanOrEqual(15);
    const lists = (f) => readFileSync(f, 'utf8').replace(/<PullRefresh\b[^>]*\/>/g, '');
    const builtIn = files.filter((f) => [...lists(f).matchAll(/<(?:FlatList|SectionList)\b[\s\S]*?\/>/g)].some((m) => /\bonRefresh=/.test(m[0]))).map((f) => relative(root, f));
    expect(builtIn).toEqual([]);
  });
});
