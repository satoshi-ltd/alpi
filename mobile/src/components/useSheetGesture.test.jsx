import React from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { act, renderHook } from '@testing-library/react';

const h = vi.hoisted(() => ({ calls: [], reduce: false, offsets: [], handlers: {}, hold: false, pending: [] }));

vi.mock('react-native-gesture-handler', () => {
  const pan = {};
  for (const key of ['onUpdate', 'onEnd']) pan[key] = (fn) => { h.handlers[key] = fn; return pan; };
  pan.activeOffsetY = (range) => { h.offsets.push(range); return pan; };
  return { Gesture: { Pan: () => pan } };
});

vi.mock('../lib/reduceMotion', () => ({ useReduceMotion: () => h.reduce }));

vi.mock('react-native-worklets', () => ({ scheduleOnRN: (fn, ...args) => fn(...args) }));

vi.mock('react-native-reanimated', () => ({
  default: {},
  useAnimatedStyle: (fn) => fn(),
  useSharedValue: (initial) => React.useRef({ value: initial }).current,
  useDerivedValue: (fn) => ({ get value() { return fn(); } }),
  withSpring: (toValue, config, done) => {
    h.calls.push({ to: toValue, config });
    if (done && h.hold) h.pending.push(done);
    else done?.(true);
    return toValue === 0 && config?.velocity < 0 ? -21 : toValue;
  },
}));

import { EXIT_SPRING, SPRING_MS, SURFACE_SPRING } from '../lib/springs';
import { SHEET_EXIT_MS, useSheetGesture } from './useSheetGesture';

beforeEach(() => {
  h.calls.length = 0;
  h.offsets.length = 0;
  h.pending.length = 0;
  h.hold = false;
  h.reduce = false;
});

const springsTo = (to) => h.calls.filter((c) => c.to === to).map((c) => c.config);

describe('useSheetGesture off-screen distance', () => {
  it('closes to 900 when the caller passes nothing', () => {
    renderHook(() => useSheetGesture(false, () => {}));
    expect(springsTo(900)).toHaveLength(1);
  });

  it('closes to the distance the caller passes', () => {
    renderHook(() => useSheetGesture(false, () => {}, 1294));
    expect(springsTo(1294)).toHaveLength(1);
    expect(springsTo(900)).toHaveLength(0);
  });

  it('parks a closed sheet at the passed distance instead of the default', () => {
    const { result } = renderHook(() => useSheetGesture(false, () => {}, 1294));
    expect(result.current.sheetStyle.transform[0].translateY).toBe(1294);
  });

  it('re-parks at the new distance when the viewport changes under a closed sheet', () => {
    const { rerender } = renderHook(({ px }) => useSheetGesture(false, () => {}, px), { initialProps: { px: 1294 } });
    h.calls.length = 0;
    rerender({ px: 1056 });
    expect(springsTo(1056)).toHaveLength(1);
  });
});

describe('useSheetGesture springs', () => {
  it('rises on the surface spring, the sheet and its backdrop together', () => {
    renderHook(() => useSheetGesture(true, () => {}, 1294));
    expect(springsTo(0)).toEqual([SURFACE_SPRING]);
    expect(springsTo(1)).toEqual([SURFACE_SPRING]);
  });

  it('leaves on the shorter exit spring', () => {
    renderHook(() => useSheetGesture(false, () => {}, 1294));
    expect(springsTo(1294)).toEqual([EXIT_SPRING]);
    expect(springsTo(0)).toEqual([EXIT_SPRING]);
    expect(SHEET_EXIT_MS).toBe(SPRING_MS.exit);
    expect(SPRING_MS.exit).toBeLessThan(SPRING_MS.surface);
  });

  it('hands the finger’s speed to the spring when a flick dismisses the sheet', () => {
    const onClose = vi.fn();
    renderHook(() => useSheetGesture(true, onClose, 1294));
    h.calls.length = 0;
    h.handlers.onEnd({ translationY: 30, velocityY: 1600 });
    expect(springsTo(1294)).toEqual([{ ...EXIT_SPRING, velocity: 1600 }]);
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('comes back up when a flick leaves it open on its next item', () => {
    const { rerender } = renderHook(({ item }) => useSheetGesture(true, () => {}, 1294, item), { initialProps: { item: 'p1' } });
    h.handlers.onEnd({ translationY: 200, velocityY: 0 });
    h.calls.length = 0;
    rerender({ item: 'p1' });
    expect(h.calls).toEqual([]);
    rerender({ item: 'r1' });
    expect(springsTo(0)).toEqual([SURFACE_SPRING]);
    expect(springsTo(1)).toHaveLength(1);
  });

  it('never draws the sheet above its rest when an upward flick overshoots', () => {
    const { result, rerender } = renderHook(({ open }) => useSheetGesture(open, () => {}, 1294), { initialProps: { open: true } });
    h.handlers.onEnd({ translationY: 0, velocityY: -3000 });
    rerender({ open: true });
    expect(result.current.sheetStyle.transform[0].translateY).toBeGreaterThanOrEqual(0);
  });

  it('hands the finger’s speed back when a short drag lets the sheet settle open', () => {
    renderHook(() => useSheetGesture(true, () => {}, 1294));
    h.calls.length = 0;
    h.handlers.onEnd({ translationY: 20, velocityY: -300 });
    expect(springsTo(0)).toEqual([{ ...SURFACE_SPRING, velocity: -300 }]);
  });
});

describe('useSheetGesture mount lifetime', () => {
  it('mounts synchronously on open so the entrance has something to animate', () => {
    const { result } = renderHook(({ open }) => useSheetGesture(open, () => {}, 1294), { initialProps: { open: false } });
    expect(result.current.mounted).toBe(false);
  });

  it('stays mounted until the exit spring settles, then unmounts', () => {
    h.hold = true;
    const { result, rerender } = renderHook(({ open }) => useSheetGesture(open, () => {}, 1294), { initialProps: { open: true } });
    h.pending.length = 0;
    rerender({ open: false });
    expect(result.current.mounted).toBe(true);
    act(() => { for (const done of h.pending.splice(0)) done(true); });
    expect(result.current.mounted).toBe(false);
  });

  it('keeps a reopened sheet when the earlier exit reports it finished late', () => {
    h.hold = true;
    const { result, rerender } = renderHook(({ open }) => useSheetGesture(open, () => {}, 1294), { initialProps: { open: true } });
    h.pending.length = 0;
    rerender({ open: false });
    const exiting = h.pending.splice(0);
    rerender({ open: true });
    act(() => { for (const done of exiting) done(true); });
    expect(result.current.mounted).toBe(true);
  });

  it('keeps the sheet when it is reopened before the exit settles', () => {
    h.hold = true;
    const { result, rerender } = renderHook(({ open }) => useSheetGesture(open, () => {}, 1294), { initialProps: { open: true } });
    h.pending.length = 0;
    rerender({ open: false });
    const exiting = h.pending.splice(0);
    rerender({ open: true });
    act(() => { for (const done of exiting) done(false); });
    expect(result.current.mounted).toBe(true);
  });
});

describe('useSheetGesture touch and motion', () => {
  it('starts the dismiss pan only after a real 8 pt drag, so a tap on Close is not stolen', () => {
    renderHook(() => useSheetGesture(true, () => {}));
    expect(h.offsets[0]).toEqual([-8, 8]);
  });

  it('opens and closes without any spring when the user asked for reduced motion', () => {
    h.reduce = true;
    const { result, rerender } = renderHook(({ open }) => useSheetGesture(open, () => {}, 1294), { initialProps: { open: true } });
    expect(h.calls).toHaveLength(0);
    rerender({ open: true });
    expect(result.current.sheetStyle.transform[0].translateY).toBe(0);
    rerender({ open: false });
    expect(h.calls).toHaveLength(0);
    expect(result.current.mounted).toBe(false);
  });
});

describe('the screen behind a phone sheet', () => {
  let captured;
  let wrapper;
  let paneWrapper;

  beforeEach(async () => {
    const { StepBackProvider, useStepBackSources } = await import('./StepBack');
    const { PaneContext } = await import('../nav/PaneContext');
    captured = { sources: [] };
    function Spy() {
      captured.sources = useStepBackSources();
      return null;
    }
    wrapper = ({ children }) => (
      <StepBackProvider>
        <Spy />
        {children}
      </StepBackProvider>
    );
    paneWrapper = ({ children }) => (
      <PaneContext.Provider value={{ twoPane: true, side: 'list' }}>{wrapper({ children })}</PaneContext.Provider>
    );
  });
  it('steps back with the sheet, following its spring and the finger down to rest', () => {
    const { result } = renderHook(() => useSheetGesture(true, () => {}, 1294), { wrapper });
    act(() => result.current.onSheetLayout({ nativeEvent: { layout: { height: 400 } } }));
    expect(captured.sources).toHaveLength(1);
    expect(captured.sources[0].value).toBe(1);
    act(() => h.handlers.onUpdate({ translationY: 100 }));
    expect(captured.sources[0].value).toBeCloseTo(0.75, 5);
    act(() => h.handlers.onUpdate({ translationY: 600 }));
    expect(captured.sources[0].value).toBe(0);
  });

  it('follows the sheet before it has measured itself, instead of jumping at the end of its spring', () => {
    const { result } = renderHook(() => useSheetGesture(true, () => {}, 1200), { wrapper });
    expect(result.current).toBeTruthy();
    act(() => h.handlers.onUpdate({ translationY: 300 }));
    expect(captured.sources[0].value).toBeCloseTo(0.5, 5);
  });

  it('lets go of the screen once the sheet has gone', () => {
    const { rerender } = renderHook(({ open }) => useSheetGesture(open, () => {}, 1294), { wrapper, initialProps: { open: true } });
    expect(captured.sources).toHaveLength(1);
    rerender({ open: false });
    expect(captured.sources).toHaveLength(0);
  });

  it('keeps the screen still on the fold and the tablet, where a sheet is a centred dialog', () => {
    renderHook(() => useSheetGesture(true, () => {}, 1294), { wrapper: paneWrapper });
    expect(captured.sources).toHaveLength(0);
  });

  it('keeps the screen still under reduced motion', () => {
    h.reduce = true;
    renderHook(() => useSheetGesture(true, () => {}, 1294), { wrapper });
    expect(captured.sources).toHaveLength(0);
  });
});
