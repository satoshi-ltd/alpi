import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';

const h = vi.hoisted(() => ({ announced: [], reduce: false, back: [], kbMetrics: undefined, kb: {}, pans: [], loops: 0, os: 'android' }));

vi.mock('react-native', () => {
  const flat = (style) => Object.assign({}, ...[style].flat(Infinity).filter(Boolean));
  const View = ({ children, style, testID, onLayout, pointerEvents, accessibilityRole }) => {
    React.useEffect(() => { onLayout?.({ nativeEvent: { layout: { height: flat(style).minHeight ?? 0 } } }); }, []);
    return React.createElement('div', { 'data-testid': testID, 'data-pe': pointerEvents, role: accessibilityRole, 'data-style': JSON.stringify(flat(style)) }, children);
  };
  const Text = ({ children, style, numberOfLines }) =>
    React.createElement('span', { 'data-lines': numberOfLines ?? 'all', 'data-style': JSON.stringify(flat(style)) }, children);
  const Pressable = ({ children, onPress, accessibilityLabel, accessibilityActions, onAccessibilityAction, style, testID }) =>
    React.createElement('button', {
      type: 'button',
      'data-testid': testID,
      onClick: onPress,
      'aria-label': accessibilityLabel,
      'data-actions': (accessibilityActions ?? []).map((a) => a.name).join(','),
      'data-style': JSON.stringify(typeof style === 'function' ? style({ pressed: false }) : style),
      onKeyDown: onAccessibilityAction ? (e) => onAccessibilityAction({ nativeEvent: { actionName: e.key } }) : undefined,
    }, typeof children === 'function' ? children({ pressed: false }) : children);
  const Modal = ({ children, visible, onRequestClose }) => {
    h.close = onRequestClose;
    return visible ? React.createElement('div', { 'data-testid': 'toast-modal' }, children) : null;
  };
  class Value {
    constructor(v) { this.v = v; }
  }
  const Animated = {
    Value,
    View: ({ children, style }) => React.createElement('div', { 'data-style': JSON.stringify(flat(style)) }, children),
    timing: () => ({}),
    sequence: () => ({}),
    loop: () => { h.loops += 1; return { start() {}, stop() {} }; },
  };
  const Keyboard = { addListener: (name, cb) => { h.kb[name] = cb; return { remove() {} }; }, metrics: () => h.kbMetrics };
  const Platform = { get OS() { return h.os; } };
  const BackHandler = { addEventListener: (name, cb) => { h.back.push(cb); return { remove() { h.back = h.back.filter((x) => x !== cb); } }; } };
  return { AccessibilityInfo: { announceForAccessibility: (t) => h.announced.push(t) }, Animated, BackHandler, Keyboard, Modal, Platform, Pressable, Text, View };
});
vi.mock('./Pressable', async () => ({ Pressable: (await import('react-native')).Pressable }));
vi.mock('react-native-gesture-handler', () => {
  const pan = () => {
    const g = { handlers: {} };
    for (const k of ['activeOffsetX', 'failOffsetY']) g[k] = () => g;
    g.onUpdate = (fn) => { g.handlers.update = fn; return g; };
    g.onEnd = (fn) => { g.handlers.end = fn; return g; };
    h.pans.push(g);
    return g;
  };
  return {
    Gesture: { Pan: pan },
    GestureDetector: ({ children }) => children,
    GestureHandlerRootView: ({ children }) => React.createElement('div', { 'data-testid': 'gesture-root' }, children),
  };
});
vi.mock('react-native-safe-area-context', () => ({
  SafeAreaView: ({ children, style }) => React.createElement('div', { 'data-testid': 'safe', 'data-style': JSON.stringify(style) }, children),
}));
vi.mock('../lib/reduceMotion', () => ({ useReduceMotion: () => h.reduce }));
vi.mock('./Icon', () => ({ Icon: ({ name }) => React.createElement('i', { 'data-icon': name }) }));
vi.mock('./Fold', () => ({ Fold: ({ shape, color, state, size }) => React.createElement('i', { 'data-fold': `${shape}|${color}|${state}|${size}` }) }));
vi.mock('../theme/ThemeContext', () => ({
  useTheme: () => ({
    colors: { bgElev: '#fefefe', ink: '#000', ink2: '#333', ink3: '#666', pressed: '#ddd', success: '#0a0', warning: '#fa0', danger: '#f00' },
    fonts: { sans: { regular: 'Geist', medium: 'Geist-M', semibold: 'Geist-S' } },
    fontSizes: { sm: 14, md: 15 },
    shadow: { toast: { shadowColor: '#000', shadowOpacity: 0.1, shadowRadius: 16, shadowOffset: { width: 0, height: 12 }, elevation: 8 } },
  }),
}));

import { state } from '../../tests/mocks/reanimated.js';
import { TOAST, TOAST_MS } from '../../../common/toastSpec.mjs';
import { FAN_IDLE_MS, REMOVE_AFTER_MS, SWIPE_DISMISS, TOAST_CLEARANCE, ToastHost, ToastProvider, _resetToastHostsForTests, useToast, useToastSubjects } from './Toast';
import { EXIT_SPRING, SURFACE_SPRING } from '../lib/springs';
import { setLockState } from '../lib/lockState';

let toast;
function Probe({ subjects = null }) {
  toast = useToast();
  useToastSubjects(subjects);
  return null;
}
function Sheetish({ open, id = 'sheet-window' }) {
  return open ? <div data-testid={id}><button type="button">Save budget</button><ToastHost /></div> : null;
}
const mount = (subjects) => render(<ToastProvider><Probe subjects={subjects} /></ToastProvider>);
const cards = () => screen.queryAllByTestId('toast-card');
const styleOf = (node) => JSON.parse(node.getAttribute('data-style'));
const cardOf = (text) => screen.getByText(text).closest('[data-testid="toast-card"]');
const summaryOf = (text) => screen.getByText(text).closest('button');

beforeEach(() => {
  h.os = 'android';
  _resetToastHostsForTests();
  h.back = [];
  h.kbMetrics = undefined;
  h.announced.length = 0;
  h.reduce = false;
  h.pans.length = 0;
  state.timings.length = 0;
  state.hold = false;
  state.pending.length = 0;
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  setLockState({ locked: false, covered: false });
});

describe('toasts and the app lock', () => {
  it('drops a toast raised while locked and hides the pile while the app is covered', () => {
    mount();
    act(() => setLockState({ locked: true }));
    act(() => { toast({ title: 'Job failed', hint: 'private reason' }); });
    expect(cards()).toHaveLength(0);
    act(() => setLockState({ locked: false }));
    act(() => { toast({ title: 'Saved' }); });
    expect(cards()).toHaveLength(1);
    act(() => setLockState({ covered: true }));
    expect(cards()).toHaveLength(0);
    act(() => setLockState({ covered: false }));
    expect(cards()).toHaveLength(1);
  });
});

describe('the anatomy of a phone toast', () => {
  it('leads a one-line toast with a status dot, one line, in a 48 pt row', () => {
    mount();
    act(() => { toast({ title: 'Workspace saved', kind: 'success' }); });
    const card = cardOf('Workspace saved');
    expect(card.querySelector('[data-testid="toast-lead-dot"]')).not.toBeNull();
    expect(screen.getByText('Workspace saved').getAttribute('data-lines')).toBe('1');
    expect(styleOf(card.querySelector('[data-testid="toast-row"]')).minHeight).toBe(TOAST.lineH);
  });

  it('stacks a title over a one-line hint in a 64 pt row that grows with the text size', () => {
    mount();
    act(() => { toast({ title: 'Reconnected', hint: 'The running turn was recovered' }); });
    expect(styleOf(cardOf('Reconnected').querySelector('[data-testid="toast-row"]')).minHeight).toBe(TOAST.hintH);
    expect(screen.getByText('The running turn was recovered').getAttribute('data-lines')).toBe('1');
  });

  it('leads a toast about a profile with its own mark in the toast’s state', () => {
    const subjects = vi.fn(() => ({ shape: 'crane', accent: '#3899e2' }));
    mount(subjects);
    act(() => { toast({ title: 'doc paused', subject: 'doc' }); });
    act(() => { toast({ title: 'labs failed', subject: { kind: 'profile', name: 'clonara', shape: 'fox', accent: '#f05940' }, kind: 'danger' }); });
    expect(cardOf('doc paused').querySelector('[data-fold]').getAttribute('data-fold')).toBe('crane|#3899e2|idle|24');
    expect(cardOf('labs failed').querySelector('[data-fold]').getAttribute('data-fold')).toBe('fox|#f05940|failed|24');
  });

  it('spans the width up to 560 pt above the footer, and rides the keyboard', () => {
    mount();
    act(() => { toast('Copied'); });
    const pile = screen.getByTestId('toast-pile');
    expect(styleOf(pile)).toMatchObject({ maxWidth: TOAST.phoneMax, marginBottom: TOAST_CLEARANCE });
    act(() => h.kb.keyboardDidShow({ endCoordinates: { height: 300 } }));
    expect(styleOf(screen.getByTestId('safe')).bottom).toBe(300);
  });

  it('reads its whole text to a screen reader once and offers Dismiss', () => {
    mount();
    act(() => { toast({ title: 'Couldn’t save settings', hint: 'Error: The daemon took too long to answer.', kind: 'danger' }); });
    const summary = summaryOf('Couldn’t save settings');
    expect(summary.getAttribute('aria-label')).toBe('Couldn’t save settings. The daemon took too long to answer.');
    expect(summary.getAttribute('data-actions')).toBe('activate,dismiss');
    expect(h.announced).toEqual(['Couldn’t save settings. The daemon took too long to answer.']);
    act(() => { toast({ title: 'Couldn’t save settings', hint: 'Error: The daemon took too long to answer.', kind: 'danger' }); });
    expect(h.announced).toHaveLength(1);
    expect(cardOf('Couldn’t save settings').getAttribute('role')).toBe('alert');
  });

  it('lifts off the page as it rises, then rests on the full float', () => {
    mount();
    act(() => { toast('Copied'); });
    expect(state.timings).toContainEqual({ to: 1, spring: SURFACE_SPRING });
  });
});

describe('where the pile is drawn', () => {
  it('floats in its own window over every sheet on iOS, letting touches through to the app', () => {
    h.os = 'ios';
    mount();
    act(() => { toast('Copied'); });
    expect(screen.getByTestId('full-window-overlay').contains(cardOf('Copied'))).toBe(true);
    expect(screen.getByTestId('gesture-root').contains(cardOf('Copied'))).toBe(true);
    expect(screen.queryByTestId('toast-modal')).toBeNull();
  });

  it('lies over the app on Android, never in a window of its own that would take every touch', () => {
    mount();
    act(() => { toast({ title: 'Couldn’t reach mirai', kind: 'danger', action: 'Retry', onAction: () => {} }); });
    expect(screen.getByTestId('toast-inline').contains(cardOf('Couldn’t reach mirai'))).toBe(true);
    expect(screen.queryByTestId('toast-modal')).toBeNull();
  });

  it('rides inside the topmost open sheet on Android, leaving the sheet usable, and comes back over the app once it closes', () => {
    const { rerender } = render(<ToastProvider><Probe /><Sheetish open /></ToastProvider>);
    act(() => { toast('Saved'); });
    expect(screen.queryByTestId('toast-modal')).toBeNull();
    expect(screen.queryByTestId('toast-inline')).toBeNull();
    expect(screen.getByTestId('sheet-window').contains(cardOf('Saved'))).toBe(true);
    expect(screen.getByText('Save budget')).toBeTruthy();
    rerender(<ToastProvider><Probe /><Sheetish open /><Sheetish open id="confirm-window" /></ToastProvider>);
    expect(screen.getByTestId('confirm-window').contains(cardOf('Saved'))).toBe(true);
    expect(screen.getByTestId('sheet-window').contains(cardOf('Saved'))).toBe(false);
    rerender(<ToastProvider><Probe /><Sheetish open={false} /></ToastProvider>);
    expect(screen.getByTestId('toast-inline').contains(cardOf('Saved'))).toBe(true);
  });

  it('keeps a card where it stood when the pile moves to another window, never rising again', () => {
    const { rerender } = render(<ToastProvider><Probe /><Sheetish open /></ToastProvider>);
    act(() => { toast('Saved'); });
    const rises = () => state.timings.filter((t) => t.to === 1 && t.spring === SURFACE_SPRING).length;
    const before = rises();
    rerender(<ToastProvider><Probe /><Sheetish open={false} /></ToastProvider>);
    expect(styleOf(cardOf('Saved')).opacity).toBe(1);
    expect(rises() - before).toBe(1);
  });

  it('puts its iOS overlay back on top after a sheet presents over it', async () => {
    h.os = 'ios';
    const { rerender } = render(<ToastProvider><Probe /></ToastProvider>);
    act(() => { toast({ title: 'Couldn’t save', kind: 'danger', action: 'Retry', onAction: () => {} }); });
    const before = screen.getByTestId('full-window-overlay');
    rerender(<ToastProvider><Probe /><Sheetish open /></ToastProvider>);
    await act(async () => { await new Promise((r) => requestAnimationFrame(r)); });
    const after = screen.getByTestId('full-window-overlay');
    expect(after).not.toBe(before);
    expect(after.contains(cardOf('Couldn’t save'))).toBe(true);
  });

  it('keeps a card’s remaining time when it moves to another window, never restarting it', () => {
    vi.useFakeTimers();
    const { rerender } = render(<ToastProvider><Probe /><Sheetish open /></ToastProvider>);
    act(() => { toast('Saved'); });
    act(() => { vi.advanceTimersByTime(TOAST_MS.line - 1200); });
    rerender(<ToastProvider><Probe /><Sheetish open={false} /></ToastProvider>);
    act(() => { vi.advanceTimersByTime(1300 + REMOVE_AFTER_MS); });
    expect(cards()).toHaveLength(0);
  });

  it('sits above a keyboard that was already up when the pile appeared', () => {
    h.kbMetrics = { height: 300 };
    mount();
    act(() => { toast('Saved'); });
    expect(styleOf(screen.getByTestId('safe')).bottom).toBe(300);
  });

  it('draws inside the sheet on iOS only through its own overlay, never twice', () => {
    h.os = 'ios';
    render(<ToastProvider><Probe /><Sheetish open /></ToastProvider>);
    act(() => { toast('Copied'); });
    expect(screen.getAllByText('Copied')).toHaveLength(1);
    expect(screen.getByTestId('full-window-overlay').contains(cardOf('Copied'))).toBe(true);
  });
});

describe('the phone pile', () => {
  it('counts a repeat within two seconds instead of stacking it', () => {
    mount();
    act(() => {
      toast('Copied');
      toast('Copied');
    });
    expect(cards()).toHaveLength(1);
    expect(screen.getByText((_, el) => el.textContent === ' ×2')).toBeTruthy();
  });

  it('keeps three, the error in front, and the rest newest first', () => {
    mount();
    act(() => {
      toast('Saved');
      toast({ title: 'Couldn’t save', kind: 'danger' });
      toast('Copied');
      toast('Renamed');
    });
    expect(cards()).toHaveLength(3);
    expect(screen.queryByText('Saved')).toBeNull();
    const front = cards().find((c) => styleOf(c).zIndex === 3);
    expect(front.textContent).toContain('Couldn’t save');
  });

  it('peeks the cards behind 10 pt above the front, 5 % narrower, and fans them on a tap', () => {
    mount();
    act(() => {
      toast('Saved');
      toast('Copied');
    });
    expect(styleOf(cardOf('Saved')).transform).toEqual([{ translateY: -TOAST.peek }, { translateX: 0 }, { scale: 0.95 }]);
    state.timings.length = 0;
    act(() => fireEvent.click(summaryOf('Copied')));
    expect(state.timings).toContainEqual({ to: -(TOAST.lineH + TOAST.gap), spring: SURFACE_SPRING });
    expect(state.timings).toContainEqual({ to: 1, spring: SURFACE_SPRING });
  });

  it('opens a toast’s whole text on a tap and settles on the next', () => {
    mount();
    act(() => { toast({ title: 'Freed 1.2 GB from caches, logs and old transcripts on casa', kind: 'success' }); });
    const title = () => screen.getByText('Freed 1.2 GB from caches, logs and old transcripts on casa');
    act(() => fireEvent.click(summaryOf('Freed 1.2 GB from caches, logs and old transcripts on casa')));
    expect(title().getAttribute('data-lines')).toBe('all');
    act(() => fireEvent.click(summaryOf('Freed 1.2 GB from caches, logs and old transcripts on casa')));
    expect(title().getAttribute('data-lines')).toBe('1');
  });

  it('holds every timer while fanned and lets go after a quiet spell', () => {
    vi.useFakeTimers();
    mount();
    act(() => {
      toast('Saved');
      toast('Copied');
    });
    act(() => fireEvent.click(summaryOf('Copied')));
    act(() => vi.advanceTimersByTime(FAN_IDLE_MS - 10));
    expect(screen.getByText('Saved')).toBeTruthy();
    act(() => vi.advanceTimersByTime(10));
    act(() => vi.advanceTimersByTime(TOAST_MS.line + REMOVE_AFTER_MS));
    expect(cards()).toHaveLength(0);
  });

  it('updates an id-pinned toast in place and tells its owner to hold while fanned', () => {
    const seen = [];
    mount();
    const undo = (title) => ({ id: 'undo', title, action: 'Undo', onAction: () => {}, onPause: () => seen.push('pause'), onResume: () => seen.push('resume') });
    act(() => { toast(undo('Deleted 1 notification')); });
    act(() => { toast(undo('Deleted 2 notifications')); });
    expect(cards()).toHaveLength(1);
    expect(screen.getByText('Deleted 2 notifications')).toBeTruthy();
    act(() => fireEvent.click(summaryOf('Deleted 2 notifications')));
    expect(seen).toEqual(['pause']);
    act(() => { toast(undo('Deleted 3 notifications')); });
    expect(seen).toEqual(['pause', 'pause']);
    act(() => fireEvent.click(summaryOf('Deleted 3 notifications')));
    expect(seen).toEqual(['pause', 'pause', 'resume']);
  });
});

describe('leaving', () => {
  it('lasts 2.8 s for one line, sinking on the exit spring before it goes', () => {
    vi.useFakeTimers();
    mount();
    act(() => { toast('Copied'); });
    act(() => vi.advanceTimersByTime(TOAST_MS.line - 1));
    expect(cards()).toHaveLength(1);
    act(() => vi.advanceTimersByTime(1));
    expect(state.timings).toContainEqual({ to: 0, spring: EXIT_SPRING });
    expect(cards()).toHaveLength(0);
  });

  it('dismisses a card swiped past 80 pt, and springs one back short of it', () => {
    vi.useFakeTimers();
    mount();
    act(() => { toast({ title: 'Couldn’t reach mirai', kind: 'danger', action: 'Retry', onAction: () => {} }); });
    const pan = h.pans.at(-1);
    act(() => pan.handlers.end({ translationX: SWIPE_DISMISS - 10, velocityX: 0 }));
    expect(cards()).toHaveLength(1);
    act(() => pan.handlers.end({ translationX: SWIPE_DISMISS + 10, velocityX: 0 }));
    act(() => vi.advanceTimersByTime(REMOVE_AFTER_MS));
    expect(cards()).toHaveLength(0);
  });

  it('dismisses from the screen reader’s Dismiss action, and from the Android back button', () => {
    mount();
    act(() => { toast('Saved'); });
    act(() => fireEvent.keyDown(summaryOf('Saved'), { key: 'dismiss' }));
    expect(cards()).toHaveLength(0);
    act(() => { toast('Copied'); });
    let handled;
    act(() => { handled = h.back[h.back.length - 1](); });
    expect(handled).toBe(true);
    expect(cards()).toHaveLength(0);
    expect(h.back).toHaveLength(0);
  });

  it('opens the fan from the strip of a card behind, never firing that card’s hidden buttons', () => {
    const undo = vi.fn();
    mount();
    act(() => {
      toast({ title: 'Deleted', action: 'Undo', onAction: undo });
      toast('Copied');
    });
    const behind = cardOf('Deleted');
    expect(behind.querySelector('[data-pe="none"]')).not.toBeNull();
    state.timings.length = 0;
    act(() => fireEvent.click(behind.querySelector('[data-testid="toast-behind"]')));
    expect(state.timings).toContainEqual({ to: -(TOAST.lineH + TOAST.gap), spring: SURFACE_SPRING });
    expect(undo).not.toHaveBeenCalled();
    expect(cardOf('Copied').querySelector('[data-testid="toast-behind"]')).toBeNull();
  });

  it('says a pinned toast again when its words change, and never a repeat', () => {
    mount();
    act(() => { toast({ id: 'undo', title: 'Deleted 1 notification', action: 'Undo', onAction: () => {} }); });
    act(() => { toast({ id: 'undo', title: 'Deleted 2 notifications', action: 'Undo', onAction: () => {} }); });
    act(() => { toast('Copied'); toast('Copied'); });
    expect(h.announced).toEqual(['Deleted 1 notification', 'Deleted 2 notifications', 'Copied']);
  });

  it('keeps an error with an action until dismissed, with a 44 pt close', () => {
    vi.useFakeTimers();
    mount();
    act(() => { toast({ title: 'Couldn’t reach mirai', kind: 'danger', action: 'Retry', onAction: () => {} }); });
    act(() => vi.advanceTimersByTime(60000));
    expect(cards()).toHaveLength(1);
    const close = screen.getByRole('button', { name: 'Dismiss' });
    expect(JSON.parse(close.getAttribute('data-style'))).toMatchObject({ width: 44, height: 44 });
    act(() => fireEvent.click(close));
    expect(cards()).toHaveLength(0);
  });

  it('runs its action once and leaves', () => {
    const retry = vi.fn();
    mount();
    act(() => { toast({ title: 'Upload failed', kind: 'danger', action: 'Retry', onAction: retry }); });
    act(() => fireEvent.click(screen.getByRole('button', { name: 'Retry' })));
    expect(retry).toHaveBeenCalledTimes(1);
    expect(cards()).toHaveLength(0);
  });

  it('comes and goes at once under reduce motion, with no spring and no beating dot', () => {
    vi.useFakeTimers();
    h.reduce = true;
    h.loops = 0;
    mount();
    act(() => { toast({ title: 'Couldn’t save', kind: 'danger' }); });
    expect(state.timings.filter((t) => t.spring)).toEqual([]);
    expect(h.loops).toBe(0);
    act(() => vi.advanceTimersByTime(TOAST_MS.action));
    expect(cards()).toHaveLength(0);
  });
});
