import React from 'react';
import { act, cleanup, render } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { SHAPES } from '../../../common/agentMarks.mjs';
import { WAKE_ASK_MS, WAKE_MS } from '../../../common/markWake.mjs';
import { palettes } from '../../../common/tokens.mjs';
import { state as anim } from '../../tests/mocks/reanimated.js';
import { parallax, stillPose } from '../lib/agentMark';
import { wakeFrame, wakeTrack } from '../lib/wakeMark';

const h = vi.hoisted(() => ({ reduce: false, app: 'active', appListeners: new Set() }));

vi.mock('react-native', () => {
  const View = ({ children, style, pointerEvents, ...p }) => React.createElement('div', { ...p, 'data-style': JSON.stringify(style ?? null) }, children);
  const AppState = {
    get currentState() { return h.app; },
    addEventListener: (_, fn) => {
      h.appListeners.add(fn);
      return { remove: () => h.appListeners.delete(fn) };
    },
  };
  return { View, AppState };
});

vi.mock('../lib/reduceMotion', () => ({ useReduceMotion: () => h.reduce }));

vi.mock('../theme/ThemeContext', () => ({
  useTheme: () => ({ colors: { ink3: '#828b97', danger: '#c14545', accent: '#14110c', markEye: palettes.light.markEye }, mode: 'light' }),
}));

const { Fold } = await import('./Fold');

const BELL = { shape: 'bell', color: '#3899e2', size: 72 };
const mark = (root) => root.querySelector('[data-mark]');
const wake = (root) => mark(root).getAttribute('data-wake');
const NEUTRAL = '#828b97';
const ring = (root) => root.querySelector('path[stroke-dasharray]');
const dim = (root) => root.querySelector(`path[fill="${NEUTRAL}"]`);
const lit = (root) => root.querySelector(`path[fill="${palettes.light.markEye}"]`);

beforeEach(() => {
  vi.useFakeTimers();
  anim.timings.length = 0;
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  h.reduce = false;
  h.app = 'active';
});

describe('Fold wake', () => {
  it('wakes a profile that goes from paused to idle, over the wake time', () => {
    const { container, rerender } = render(<Fold {...BELL} state="paused" />);
    expect(wake(container)).toBeNull();
    rerender(<Fold {...BELL} state="idle" />);
    expect(wake(container)).toBe('paused');
    expect(anim.timings.at(-1)).toMatchObject({ to: WAKE_MS, duration: WAKE_MS });
    expect(ring(container)).not.toBeNull();
    expect(dim(container)).not.toBeNull();
    expect(lit(container)).not.toBeNull();
    expect(container.querySelectorAll('path')).toHaveLength(4);
    expect(lit(container).getAttribute('d')).toMatch(/^M.*Z M.*Z$/);
  });

  it('wires the frame at the start of the wake into the drawing: outline in, body out, sleepy eyes in neutral ink', () => {
    const { container, rerender } = render(<Fold {...BELL} state="paused" />);
    rerender(<Fold {...BELL} state="idle" />);
    const spec = SHAPES.bell;
    const first = wakeFrame(wakeTrack(spec, 72), spec, 0, 'paused', parallax(stillPose('idle', 72)));
    expect(lit(container).getAttribute('d')).toBe(first.d);
    expect(dim(container).getAttribute('d')).toBe(first.d);
    expect(ring(container).getAttribute('stroke-opacity')).toBe('1');
    expect(dim(container).getAttribute('fill-opacity')).toBe('1');
    expect(lit(container).getAttribute('fill-opacity')).toBe('0');
    expect(container.querySelector('path[fill="#3899e2"]').getAttribute('fill-opacity')).toBe('0');
  });

  it('draws a born profile with no outline', () => {
    const { container } = render(<Fold {...BELL} wake />);
    expect(wake(container)).toBe('born');
    expect(ring(container)).toBeNull();
    expect(container.querySelectorAll('path')).toHaveLength(3);
    expect(anim.timings.at(-1)).toMatchObject({ to: WAKE_MS, duration: WAKE_MS });
  });

  it('wakes Twin the same way', () => {
    const { container } = render(<Fold shape="twin" size={72} wake />);
    expect(wake(container)).toBe('born');
  });

  it('hands over to the idle mark when the wake is over', () => {
    const { container, rerender } = render(<Fold {...BELL} state="paused" />);
    rerender(<Fold {...BELL} state="idle" />);
    act(() => { vi.advanceTimersByTime(WAKE_MS + 100); });
    expect(wake(container)).toBeNull();
    expect(ring(container)).toBeNull();
    expect(dim(container)).toBeNull();
    expect(lit(container)).not.toBeNull();
    expect(container.querySelectorAll('path')).toHaveLength(2);
  });

  it('does not wake without being asked, from a state that was not paused, or into a state that is not idle', () => {
    const plain = render(<Fold {...BELL} state="idle" />);
    expect(wake(plain.container)).toBeNull();
    plain.unmount();
    for (const before of ['working', 'needs', 'done', 'failed', 'offline']) {
      const view = render(<Fold {...BELL} state={before} />);
      view.rerender(<Fold {...BELL} state="idle" />);
      expect(wake(view.container)).toBeNull();
      view.unmount();
    }
    const view = render(<Fold {...BELL} state="paused" />);
    view.rerender(<Fold {...BELL} state="working" />);
    expect(wake(view.container)).toBeNull();
  });

  it('never plays under reduce motion, below 20 px, on a still mark or with the app in the background', () => {
    h.reduce = true;
    const reduced = render(<Fold {...BELL} wake />);
    expect(wake(reduced.container)).toBeNull();
    reduced.unmount();
    h.reduce = false;
    const small = render(<Fold {...BELL} size={16} wake />);
    expect(wake(small.container)).toBeNull();
    small.unmount();
    const still = render(<Fold {...BELL} wake still />);
    expect(wake(still.container)).toBeNull();
    still.unmount();
    h.app = 'background';
    const away = render(<Fold {...BELL} wake />);
    expect(wake(away.container)).toBeNull();
  });

  it('leaves the wake at once if the mark moves on to another state meanwhile', () => {
    const { container, rerender } = render(<Fold {...BELL} state="paused" />);
    rerender(<Fold {...BELL} state="idle" />);
    expect(wake(container)).toBe('paused');
    rerender(<Fold {...BELL} state="needs" />);
    expect(wake(container)).toBeNull();
  });

  it('wakes again the next time it is resumed', () => {
    const { container, rerender } = render(<Fold {...BELL} state="paused" />);
    rerender(<Fold {...BELL} state="idle" />);
    act(() => { vi.advanceTimersByTime(WAKE_MS + 100); });
    rerender(<Fold {...BELL} state="paused" />);
    rerender(<Fold {...BELL} state="idle" />);
    expect(wake(container)).toBe('paused');
  });

  it('starts the idle loops from their first frame when the wake ends, and keeps the seeded phase for a mark that never woke', () => {
    const idle = render(<Fold {...BELL} seed="doc" state="idle" />);
    const seeded = anim.timings.at(-1);
    expect(seeded.to).toBeGreaterThan(seeded.duration / 1000);
    idle.unmount();
    anim.timings.length = 0;
    const { rerender } = render(<Fold {...BELL} seed="doc" state="paused" />);
    rerender(<Fold {...BELL} seed="doc" state="idle" />);
    act(() => { vi.advanceTimersByTime(WAKE_MS + 100); });
    const handed = anim.timings.at(-1);
    expect(handed.duration).toBe(seeded.duration);
    expect(handed.to).toBe(handed.duration / 1000);
  });

  it('restarts the clock when a second resume lands inside the first wake', () => {
    const { container, rerender } = render(<Fold {...BELL} state="paused" />);
    rerender(<Fold {...BELL} state="idle" />);
    act(() => { vi.advanceTimersByTime(200); });
    rerender(<Fold {...BELL} state="paused" />);
    expect(wake(container)).toBeNull();
    act(() => { vi.advanceTimersByTime(100); });
    rerender(<Fold {...BELL} state="idle" />);
    expect(wake(container)).toBe('paused');
    act(() => { vi.advanceTimersByTime(WAKE_MS - 20); });
    expect(wake(container)).toBe('paused');
    act(() => { vi.advanceTimersByTime(100); });
    expect(wake(container)).toBeNull();
  });

  it('plays once for a born mark that is first drawn paused and then resumed', () => {
    const { container, rerender } = render(<Fold {...BELL} state="paused" wake />);
    rerender(<Fold {...BELL} state="idle" wake />);
    expect(wake(container)).toBe('paused');
    act(() => { vi.advanceTimersByTime(WAKE_MS + 100); });
    expect(wake(container)).toBeNull();
    act(() => { vi.advanceTimersByTime(100); });
    expect(wake(container)).toBeNull();
  });

  it('wakes a born mark that was held back only while the ask is fresh', () => {
    const early = render(<Fold {...BELL} wake still />);
    act(() => { vi.advanceTimersByTime(WAKE_ASK_MS - 100); });
    early.rerender(<Fold {...BELL} wake />);
    expect(wake(early.container)).toBe('born');
    early.unmount();
    const late = render(<Fold {...BELL} wake still />);
    act(() => { vi.advanceTimersByTime(WAKE_ASK_MS + 100); });
    late.rerender(<Fold {...BELL} wake />);
    expect(wake(late.container)).toBeNull();
  });
});
