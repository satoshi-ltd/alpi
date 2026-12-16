import { MARK_SIZES } from '../../../../common/agentMarks.mjs';
import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render } from '@testing-library/react';

const nav = vi.hoisted(() => ({ listeners: {}, motion: null, routes: [{ key: 'index' }, { key: 'chat' }], rect: [150, 60, 28, 28], layout: true }));

vi.mock('react-native', async () => {
  const React = await import('react');
  const View = React.forwardRef(({ children, testID, style, onLayout }, ref) => {
    React.useImperativeHandle(ref, () => ({ measureInWindow: (cb) => cb(...nav.rect) }));
    React.useEffect(() => { if (nav.layout) onLayout?.({ nativeEvent: { layout: {} } }); }, []);
    return React.createElement('div', { 'data-testid': testID, 'data-style': JSON.stringify(style) }, children);
  });
  class Value { constructor(v) { this.v = v; } interpolate(c) { return { interpolate: c }; } }
  const op = (name) => (...a) => Object.assign(new Value(0), { op: name, args: a });
  return { View, Animated: { View, Value, add: op('add'), multiply: op('multiply'), subtract: op('subtract') } };
});
vi.mock('expo-router', () => {
  const navigation = {
    addListener: (name, fn) => { nav.listeners[name] = fn; return () => { delete nav.listeners[name]; }; },
    getState: () => ({ routes: nav.routes }),
  };
  return { useNavigation: () => navigation };
});
vi.mock('react-native-screens', () => ({
  useTransitionProgress: () => {
    if (!nav.motion) throw new Error('outside native stack');
    return nav.motion;
  },
}));
vi.mock('../../components/Fold', () => ({ Fold: ({ size, shape }) => React.createElement('i', { 'data-testid': 'fold', 'data-size': size, 'data-shape': shape }) }));

const { Animated } = await import('react-native');
const store = await import('./handoff');
const { HandoffLayer } = await import('./HandoffLayer');
const { HandoffSlot } = await import('./HandoffSlot');
const { HandoffScreen, useHandoffScreen } = await import('./transitionMotion');

const FROM = { x: 20, y: 300, width: 56, height: 64 };

afterEach(() => {
  cleanup();
  act(() => store.endHandoff());
  nav.listeners = {};
  nav.motion = null;
  nav.routes = [{ key: 'index' }, { key: 'chat' }];
  nav.rect = [150, 60, 28, 28];
  nav.layout = true;
  vi.useRealTimers();
});

function Screen({ name = 'doc', enabled = true, track = null }) {
  const handoff = useHandoffScreen(name, enabled);
  return (
    <HandoffScreen.Provider value={handoff}>
      <HandoffSlot track={track}><i data-testid="header-mark" /></HandoffSlot>
      <HandoffLayer />
    </HandoffScreen.Provider>
  );
}

describe('handoff store', () => {
  it('re-aims a landed flight at where the header mark now rests, and never one still in the air', () => {
    store.beginHandoff({ name: 'doc', shape: 'bell', accent: '#3899e2', from: FROM });
    const motion = { progress: new Animated.Value(0) };
    store.aimHandoff('doc', { x: 150, y: 60, width: 40, height: 40 }, motion);
    expect(store.reaimHandoff('doc', { x: 120, y: 64, width: 28, height: 28 })).toBe(false);
    store.landHandoff('doc');
    expect(store.reaimHandoff('lingo', { x: 0, y: 0, width: 28, height: 28 })).toBe(false);
    expect(store.reaimHandoff('doc', { x: 120, y: 64, width: 28, height: 28 })).toBe(true);
    expect(store.currentHandoff().to).toEqual({ x: 120, y: 64, width: 28, height: 28 });
    expect(store.currentHandoff().phase).toBe('rest');
  });

  it('measures a header mark that moves after landing, so the back flight leaves from where it is', () => {
    nav.motion = { progress: new Animated.Value(0), closing: new Animated.Value(0) };
    store.beginHandoff({ name: 'doc', shape: 'bell', accent: '#3899e2', from: FROM });
    store.aimHandoff('doc', { x: 150, y: 60, width: 40, height: 40 }, nav.motion);
    store.landHandoff('doc');
    const view = render(<Screen track="a" />);
    expect(store.currentHandoff().to).toEqual({ x: 150, y: 60, width: 28, height: 28 });
    nav.rect = [102, 64, 28, 28];
    view.rerender(<Screen track="a" />);
    expect(store.currentHandoff().to.x).toBe(150);
    view.rerender(<Screen track="b" />);
    expect(store.currentHandoff().to).toEqual({ x: 102, y: 64, width: 28, height: 28 });
  });

  it('leaves a lift to its first layout: a slot not yet laid out does not drop the flight', () => {
    nav.motion = { progress: new Animated.Value(0), closing: new Animated.Value(0) };
    nav.layout = false;
    nav.rect = [0, 0, 0, 0];
    store.beginHandoff({ name: 'doc', shape: 'bell', accent: '#3899e2', from: FROM });
    render(<Screen />);
    expect(store.currentHandoff()?.phase).toBe('lift');
  });

  it('keeps the same flight when a landed mark is measured where it already rests', () => {
    store.beginHandoff({ name: 'doc', shape: 'bell', accent: '#3899e2', from: FROM });
    store.aimHandoff('doc', { x: 150, y: 60, width: 40, height: 40 }, { progress: new Animated.Value(0) });
    store.landHandoff('doc');
    const landed = store.currentHandoff();
    expect(store.reaimHandoff('doc', { x: 150, y: 60, width: 40, height: 40 })).toBe(true);
    expect(store.currentHandoff()).toBe(landed);
  });

  it('re-measures when a cancelled back flight settles, so a header that changed form meanwhile is found', () => {
    nav.motion = { progress: new Animated.Value(0), closing: new Animated.Value(0) };
    store.beginHandoff({ name: 'doc', shape: 'bell', accent: '#3899e2', from: FROM });
    store.aimHandoff('doc', { x: 150, y: 60, width: 40, height: 40 }, nav.motion);
    store.landHandoff('doc');
    render(<Screen />);
    act(() => store.flyBack('doc', nav.motion));
    nav.rect = [90, 70, 28, 28];
    act(() => store.landHandoff('doc'));
    expect(store.currentHandoff().phase).toBe('rest');
    expect(store.currentHandoff().to).toEqual({ x: 90, y: 70, width: 28, height: 28 });
  });

  it('flies between the two marks’ centres and shrinks from the row size to the header size', () => {
    const path = store.flightPath(FROM, { x: 150, y: 60, width: 28, height: 28 }, 40, 28);
    expect(path).toEqual({ left: 28, top: 312, dx: 116, dy: -258, scale: 0.7 });
  });

  it('lands at the size the header slot measures, and at the resting hero size when it has none', () => {
    expect(store.landingSize({ x: 150, y: 60, width: 48, height: 48 })).toBe(48);
    expect(store.landingSize({ x: 0, y: 0, width: 0, height: 0 })).toBe(MARK_SIZES.list);
    expect(store.landingSize(null)).toBe(MARK_SIZES.list);
    expect(store.flightPath(FROM, { x: 150, y: 60, width: 48, height: 48 }, 40, store.landingSize({ width: 48 })).scale).toBe(1.2);
  });

  it('drops a lift that never finds its header', () => {
    vi.useFakeTimers();
    store.beginHandoff({ name: 'doc', shape: 'bell', accent: '#3899e2', from: FROM });
    expect(store.currentHandoff().phase).toBe('lift');
    act(() => vi.advanceTimersByTime(store.LIFT_TIMEOUT_MS));
    expect(store.currentHandoff()).toBeNull();
  });

  it('lands on its own when the transition end never arrives, so the header mark never stays hidden', () => {
    vi.useFakeTimers();
    store.beginHandoff({ name: 'doc', shape: 'bell', accent: '#3899e2', from: FROM });
    store.aimHandoff('doc', { x: 150, y: 60, width: 28, height: 28 }, { progress: 0 });
    expect(store.currentHandoff().phase).toBe('open');
    act(() => vi.advanceTimersByTime(store.LAND_TIMEOUT_MS));
    expect(store.currentHandoff().phase).toBe('rest');
  });
});

describe('handoff into the chat header', () => {
  it('aims at the header slot, hides both copies while the mark flies, and lands with the transition', () => {
    nav.motion = { progress: new Animated.Value(0), closing: new Animated.Value(0) };
    store.beginHandoff({ name: 'doc', shape: 'bell', accent: '#3899e2', from: FROM });
    const { getByTestId, queryByTestId } = render(<Screen />);
    const f = store.currentHandoff();
    expect(f.phase).toBe('open');
    expect(f.to).toEqual({ x: 150, y: 60, width: 28, height: 28 });
    expect(f.motion).toBe(nav.motion);
    expect(JSON.parse(getByTestId('handoff-slot').getAttribute('data-style')).opacity).toBe(0);
    expect(store.flying(f, 'doc')).toBe(true);
    expect(getByTestId('fold').getAttribute('data-size')).toBe('40');
    act(() => nav.listeners.transitionEnd({ data: { closing: false } }));
    expect(store.currentHandoff().phase).toBe('rest');
    expect(queryByTestId('handoff-layer')).toBeNull();
    expect(JSON.parse(getByTestId('handoff-slot').getAttribute('data-style')).opacity).toBe(1);
  });

  it('carries the mark home on the way back, returns it when the swipe is cancelled, and clears when the chat closes', () => {
    nav.motion = { progress: new Animated.Value(0), closing: new Animated.Value(0) };
    store.beginHandoff({ name: 'doc', shape: 'bell', accent: '#3899e2', from: FROM });
    const { queryByTestId } = render(<Screen />);
    act(() => nav.listeners.transitionEnd({ data: { closing: false } }));
    act(() => nav.listeners.transitionStart({ target: 'chat', data: { closing: true } }));
    expect(store.currentHandoff().phase).toBe('back');
    expect(queryByTestId('handoff-layer')).not.toBeNull();
    act(() => nav.listeners.gestureCancel());
    expect(store.currentHandoff().phase).toBe('rest');
    act(() => nav.listeners.transitionStart({ target: 'chat', data: { closing: true } }));
    act(() => nav.listeners.transitionEnd({ data: { closing: true } }));
    expect(store.currentHandoff()).toBeNull();
  });

  it('drops the flight instead of flying home when another screen covers the chat', () => {
    nav.motion = { progress: new Animated.Value(0), closing: new Animated.Value(0) };
    store.beginHandoff({ name: 'doc', shape: 'bell', accent: '#3899e2', from: FROM });
    const { queryByTestId } = render(<Screen />);
    act(() => nav.listeners.transitionEnd({ data: { closing: false } }));
    nav.routes = [{ key: 'index' }, { key: 'chat' }, { key: 'settings' }];
    act(() => nav.listeners.transitionStart({ target: 'chat', data: { closing: true } }));
    expect(store.currentHandoff()).toBeNull();
    expect(queryByTestId('handoff-layer')).toBeNull();
  });

  it('keeps the row mark on screen until a header has been found', () => {
    store.beginHandoff({ name: 'doc', shape: 'bell', accent: '#3899e2', from: FROM });
    expect(store.flying(store.currentHandoff(), 'doc')).toBe(false);
  });

  it('leaves the header alone outside a native stack, on a fold or under reduce motion', () => {
    store.beginHandoff({ name: 'doc', shape: 'bell', accent: '#3899e2', from: FROM });
    const { getByTestId } = render(<Screen />);
    expect(store.currentHandoff().phase).toBe('lift');
    expect(() => getByTestId('handoff-slot')).toThrow();
    expect(getByTestId('header-mark')).toBeTruthy();
  });

  it('ignores a flight meant for another profile', () => {
    nav.motion = { progress: new Animated.Value(0), closing: new Animated.Value(0) };
    store.beginHandoff({ name: 'lingo', shape: 'kite', accent: '#9b5ad9', from: FROM });
    render(<Screen name="doc" />);
    expect(store.currentHandoff().phase).toBe('lift');
  });
});
