import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';

const h = vi.hoisted(() => ({
  window: { width: 390, height: 844 },
  insets: { top: 47, bottom: 34 },
  selection: vi.fn(),
  reduce: false,
  dims: [],
  pan: null,
}));

vi.mock('../lib/haptics', () => ({ selection: h.selection }));
vi.mock('../lib/reduceMotion', () => ({ useReduceMotion: () => h.reduce }));
vi.mock('react-native-safe-area-context', () => ({ useSafeAreaInsets: () => h.insets }));
vi.mock('../nav/PaneContext', () => ({ usePane: () => ({ twoPane: false }) }));
vi.mock('react-native-gesture-handler', () => {
  const chain = () => {
    const g = { handlers: {} };
    g.minDistance = (d) => { g.min = d; return g; };
    g.onStart = (fn) => { g.handlers.start = fn; return g; };
    return g;
  };
  return {
    Gesture: { Pan: () => { h.pan = chain(); return h.pan; } },
    GestureDetector: ({ children }) => children,
    GestureHandlerRootView: ({ children }) => React.createElement('div', { 'data-testid': 'gesture-root' }, children),
  };
});
vi.mock('react-native', () => {
  const View = ({ children, style, testID, accessibilityRole, accessibilityLabel, onAccessibilityEscape, pointerEvents }) =>
    React.createElement('div', {
      'data-testid': testID,
      role: accessibilityRole,
      'aria-label': accessibilityLabel,
      'data-pe': pointerEvents,
      'data-style': JSON.stringify([style].flat(Infinity).reduce((a, s) => Object.assign(a, s), {})),
      onKeyDown: onAccessibilityEscape ? (e) => e.key === 'Escape' && onAccessibilityEscape() : undefined,
    }, children);
  const Text = ({ children, style }) => React.createElement('span', { 'data-style': JSON.stringify(style) }, children);
  const Pressable = ({ children, onPress, style, testID, accessibilityRole, accessibilityLabel, disabled }) =>
    React.createElement('button', {
      type: 'button',
      'data-testid': testID,
      role: accessibilityRole,
      'aria-label': accessibilityLabel,
      disabled,
      onClick: onPress,
      'data-style': JSON.stringify(typeof style === 'function' ? style({ pressed: false }) : style),
    }, typeof children === 'function' ? children({ pressed: false }) : children);
  const ScrollView = ({ children, style }) => React.createElement('div', { 'data-max-height': String(style?.maxHeight) }, children);
  const Modal = ({ children, visible, onRequestClose }) =>
    visible ? React.createElement('div', { 'data-testid': 'modal', onKeyUp: (e) => e.key === 'Back' && onRequestClose?.() }, children) : null;
  return {
    Modal,
    Pressable,
    ScrollView,
    Text,
    View,
    useWindowDimensions: () => h.window,
    Dimensions: { addEventListener: (type, fn) => { h.dims.push(fn); return { remove: () => {} }; } },
  };
});
vi.mock('./Pressable', async () => ({ Pressable: (await import('react-native')).Pressable }));
vi.mock('../theme/ThemeContext', () => ({
  useTheme: () => ({
    shadow: { popover: { shadowOpacity: 0.1, shadowOffset: { width: 0, height: 12 }, elevation: 8 } },
    colors: { bg: '#fff', bgSide: '#f6f6f6', bgElev: '#fefefe', ink: '#000', dangerText: '#a00', selected: '#eee', pressed: '#ddd' },
    fonts: { sans: { regular: 'Geist' } },
    fontSizes: { md: 15 },
  }),
}));

import { state } from '../../tests/mocks/reanimated.js';
import { POPOVER_EDGE, POPOVER_GAP, POPOVER_W } from './sheetStyles';
import { alpha, nestInset, space } from '../theme/tokens';
import { SURFACE_SPRING, EXIT_SPRING } from '../lib/springs';
import { DIM_TO, LIFT_TO, LiftedMenu, MENU_FROM, ROW_STAGGER_CAP_MS, ROW_STAGGER_MS, liftedMenuPlacement } from './LiftedMenu';

const ROW = { x: 0, y: 200, width: 390, height: 64 };
const actions = (spy = vi.fn()) => [
  { id: 'pin', label: 'Pin', onPress: spy },
  { id: 'pause', label: 'Pause profile', onPress: vi.fn() },
  { id: 'settings', label: 'Open settings', onPress: vi.fn() },
  { id: 'sep-danger', divider: true },
  { id: 'delete', label: 'Delete profile…', danger: true, onPress: vi.fn() },
];

const styleOf = (id) => JSON.parse(screen.getByTestId(id).getAttribute('data-style'));

function show(props = {}) {
  return render(
    <LiftedMenu open anchor={ROW} label="@doc, profile" actions={actions()} onClose={vi.fn()} renderLifted={() => <span>doc row</span>} {...props} />,
  );
}

beforeEach(() => {
  h.reduce = false;
  h.selection.mockClear();
  h.dims.length = 0;
  state.timings.length = 0;
  state.delays.length = 0;
  state.hold = false;
  state.pending.length = 0;
});
afterEach(cleanup);

describe('where the lifted menu opens', () => {
  it('opens right under the row, unfolding from its top corner', () => {
    const place = liftedMenuPlacement(ROW, 390, 844, h.insets);
    expect(place.above).toBe(false);
    expect(place.top).toBe(ROW.y + ROW.height + POPOVER_GAP);
    expect(place.left).toBe(space.s5);
    expect(place.maxHeight).toBe(844 - 34 - POPOVER_EDGE - (ROW.y + ROW.height + POPOVER_GAP) - 2 * nestInset);
  });

  it('opens above a row in the lower third, unfolding from its bottom corner', () => {
    const low = { ...ROW, y: 640 };
    const place = liftedMenuPlacement(low, 390, 844, h.insets);
    expect(place.above).toBe(true);
    expect(place.bottom).toBe(844 - 640 + POPOVER_GAP);
    expect(place.top).toBeUndefined();
    expect(place.maxHeight).toBe(640 - POPOVER_GAP - 47 - POPOVER_EDGE - 2 * nestInset);
  });

  it('stays on screen beside a row that starts off the right edge', () => {
    const place = liftedMenuPlacement({ ...ROW, x: 300, width: 280 }, 390, 844, h.insets);
    expect(place.left).toBe(390 - POPOVER_W - POPOVER_EDGE);
  });

  it('keeps a capped menu, padding included, inside the safe area in landscape', () => {
    const place = liftedMenuPlacement({ x: 0, y: 200, width: 390, height: 64 }, 844, 390, { top: 0, bottom: 21 });
    expect(place.above).toBe(true);
    const boxTop = 200 - POPOVER_GAP - place.maxHeight - 2 * nestInset;
    expect(boxTop).toBeGreaterThanOrEqual(POPOVER_EDGE);
  });

  it('draws the menu where the placement says, scaling from the matching corner', () => {
    show({ anchor: { ...ROW, y: 640 } });
    const menu = styleOf('lifted-menu');
    expect(menu.bottom).toBe(844 - 640 + POPOVER_GAP);
    expect(menu.transformOrigin).toBe('bottom left');
    expect(menu.width).toBe(POPOVER_W);
  });
});

describe('the lifted row and its menu', () => {
  it('lifts a copy of the row in place, raised and 2 % larger, over a list dimmed toward the page', () => {
    const { rerender } = show();
    rerender(<LiftedMenu open anchor={ROW} label="@doc, profile" actions={actions()} onClose={vi.fn()} renderLifted={() => <span>doc row</span>} />);
    const row = styleOf('lifted-row');
    expect([row.left, row.top, row.width, row.height]).toEqual([ROW.x, ROW.y, ROW.width, ROW.height]);
    expect(row.backgroundColor).toBe('#fefefe');
    expect(row.shadowOpacity).toBe(0.1);
    expect(row.transform).toEqual([{ scale: LIFT_TO }]);
    expect(screen.getByText('doc row')).toBeTruthy();
    const dim = styleOf('lifted-dim');
    expect(dim.backgroundColor).toBe('#fff');
    expect(dim.opacity).toBe(DIM_TO);
  });

  it('never clips its own shadow: the menu and the lifted row carry no overflow clip', () => {
    show();
    expect(styleOf('lifted-menu').overflow).toBeUndefined();
    expect(styleOf('lifted-row').overflow).toBeUndefined();
  });

  it('lifts the row off the list with its own rise and the menu with its fade', () => {
    const props = { open: true, anchor: ROW, label: 'x', actions: actions(), onClose: vi.fn(), renderLifted: () => <span>doc row</span> };
    const { rerender } = render(<LiftedMenu {...props} />);
    expect(styleOf('lifted-row')).toMatchObject({ shadowOffset: { width: 0, height: 2 }, shadowOpacity: 0.1 });
    expect(styleOf('lifted-menu')).toMatchObject({ shadowOffset: { width: 0, height: 2 }, shadowOpacity: 0.1 });
    expect(styleOf('lifted-menu').elevation).toBeCloseTo(8 * 2 / 12, 6);
    rerender(<LiftedMenu {...props} />);
    expect(styleOf('lifted-row')).toMatchObject({ shadowOffset: { width: 0, height: 12 }, shadowOpacity: 0.1, elevation: 8 });
    expect(styleOf('lifted-menu')).toMatchObject({ shadowOffset: { width: 0, height: 12 }, shadowOpacity: 0.1, elevation: 8 });
  });

  it('opens on the surface spring from 90 % with a selection haptic', () => {
    show();
    expect(h.selection).toHaveBeenCalledTimes(1);
    expect(state.timings).toContainEqual({ to: 1, spring: SURFACE_SPRING });
    expect(MENU_FROM).toBe(0.9);
  });

  it('cascades its rows 18 ms apart, the delete last behind a gap', () => {
    show();
    expect(state.delays).toEqual([0, 18, 36, 54]);
    const items = screen.getAllByRole('menuitem').map((b) => b.getAttribute('aria-label'));
    expect(items).toEqual(['Pin', 'Pause profile', 'Open settings', 'Delete profile…']);
    expect(screen.getAllByTestId('action-group-gap')).toHaveLength(1);
  });

  it('caps the cascade for a long list', () => {
    const many = Array.from({ length: 9 }, (_, i) => ({ id: `a${i}`, label: `A${i}`, onPress: vi.fn() }));
    show({ actions: many });
    expect(Math.max(...state.delays)).toBe(ROW_STAGGER_CAP_MS);
    expect(state.delays.slice(0, 3)).toEqual([0, ROW_STAGGER_MS, 2 * ROW_STAGGER_MS]);
  });

  it('dims a disabled row like the action sheet does and never runs it', () => {
    const run = vi.fn();
    show({ actions: [{ id: 'x', label: 'Locked', disabled: true, onPress: run }] });
    const row = screen.getByRole('menuitem', { name: 'Locked' });
    expect(JSON.parse(row.getAttribute('data-style')).opacity).toBe(alpha.disabled);
    expect(row.disabled).toBe(true);
  });

  it('hosts its own gesture root so the swipe works inside the modal on Android', () => {
    show();
    expect(screen.getByTestId('gesture-root').contains(screen.getByTestId('lifted-veil'))).toBe(true);
  });

  it('is announced as a menu named after the row', () => {
    show();
    expect(screen.getByRole('menu').getAttribute('aria-label')).toBe('@doc, profile');
  });

  it('runs the chosen action after closing', () => {
    const pin = vi.fn();
    const onClose = vi.fn();
    show({ actions: actions(pin), onClose });
    fireEvent.click(screen.getByRole('menuitem', { name: 'Pin' }));
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(pin).toHaveBeenCalledTimes(1);
  });
});

describe('setting the row back down', () => {
  it('closes on a tap outside, a swipe, the back button, the escape gesture and a rotation', () => {
    const onClose = vi.fn();
    const { container } = show({ onClose });
    fireEvent.click(screen.getByTestId('lifted-veil'));
    expect(h.pan.min).toBeGreaterThan(0);
    h.pan.handlers.start();
    fireEvent.keyUp(screen.getByTestId('modal'), { key: 'Back' });
    fireEvent.keyDown(container.querySelector('[data-pe="auto"]'), { key: 'Escape' });
    act(() => h.dims.at(-1)());
    expect(onClose).toHaveBeenCalledTimes(5);
  });

  it('keeps its content through the exit spring and unmounts once it settles', () => {
    state.hold = true;
    const props = { anchor: ROW, label: 'x', actions: actions(), onClose: vi.fn(), renderLifted: () => <span>doc row</span> };
    const { rerender } = render(<LiftedMenu open {...props} />);
    rerender(<LiftedMenu open={false} {...props} anchor={null} actions={[]} renderLifted={null} />);
    expect(state.timings.at(-1)).toEqual({ to: 0, spring: EXIT_SPRING });
    expect(screen.getByText('doc row')).toBeTruthy();
    expect(screen.getAllByRole('menuitem')).toHaveLength(4);
    expect(screen.getByTestId('lifted-menu').closest('[data-pe]').getAttribute('data-pe')).toBe('none');
    act(() => state.pending.splice(0).forEach((done) => done(true)));
    expect(screen.queryByTestId('modal')).toBeNull();
  });

  it('a late settle never unmounts a menu that was opened again', () => {
    state.hold = true;
    const props = { anchor: ROW, label: 'x', actions: actions(), onClose: vi.fn(), renderLifted: () => <span>doc row</span> };
    const { rerender } = render(<LiftedMenu open {...props} />);
    rerender(<LiftedMenu open={false} {...props} />);
    const late = state.pending.splice(0);
    rerender(<LiftedMenu open {...props} />);
    act(() => late.forEach((done) => done(true)));
    expect(screen.getByTestId('modal')).toBeTruthy();
  });
});

describe('under reduced motion', () => {
  it('shows the menu without the lift, the scale or the cascade, and closes at once', () => {
    h.reduce = true;
    const props = { anchor: ROW, label: 'x', actions: actions(), onClose: vi.fn(), renderLifted: () => <span>doc row</span> };
    const { rerender } = render(<LiftedMenu open {...props} />);
    rerender(<LiftedMenu open {...props} />);
    expect(styleOf('lifted-row').transform).toEqual([{ scale: 1 }]);
    expect(styleOf('lifted-menu').transform).toEqual([{ scale: 1 }]);
    expect(styleOf('lifted-menu').opacity).toBe(1);
    expect(state.delays).toEqual([]);
    expect(state.timings.filter((t) => t.spring)).toEqual([]);
    rerender(<LiftedMenu open={false} {...props} />);
    expect(screen.queryByTestId('modal')).toBeNull();
  });
});
