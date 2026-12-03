import { scaleFontSizes } from '../theme/textScale';
import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render, screen } from '@testing-library/react';

afterEach(cleanup);

const h = vi.hoisted(() => ({
  window: { width: 834, height: 1194 },
  insets: { bottom: 0 },
  offScreen: [],
  keyboard: {},
  mounted: null,
}));

vi.mock('react-native', () => {
  const View = ({ children, style, ...p }) => React.createElement('div', { ...p, 'data-vstyle': JSON.stringify(style) }, children);
  const Text = ({ children, style, ...p }) => React.createElement('span', { ...p, 'data-text-style': JSON.stringify(style) }, children);
  const Pressable = ({ children, onPress, hitSlop, style, accessibilityLabel, accessibilityHint, ...p }) =>
    React.createElement(
      'button',
      {
        type: 'button',
        onClick: onPress,
        'aria-label': accessibilityLabel,
        'data-hint': accessibilityHint,
        'data-tap': JSON.stringify(typeof style === 'function' ? style({ pressed: false }) : style),
      },
      typeof children === 'function' ? children({ pressed: false }) : children,
    );
  const Modal = ({ children, visible, supportedOrientations }) =>
    visible
      ? React.createElement('div', { 'data-orientations': (supportedOrientations ?? []).join(',') }, children)
      : null;
  return {
    Keyboard: {
      addListener: (event, fn) => {
        h.keyboard[event] = fn;
        return { remove: () => { delete h.keyboard[event]; } };
      },
    },
    Modal,
    Pressable,
    Text,
    View,
    useWindowDimensions: () => h.window,
  };
});

vi.mock('react-native-reanimated', () => ({
  useAnimatedStyle: (fn) => fn(),
  default: {
    View: ({ children, style, pointerEvents, onLayout }) =>
      React.createElement(
        'div',
        {
          'data-layout': onLayout ? (onLayout === h.layout ? 'sheet' : 'other') : '',
          'data-style': JSON.stringify(Object.assign({}, ...[].concat(style))),
          'data-pe': pointerEvents ?? '',
        },
        children,
      ),
  },
}));
vi.mock('react-native-gesture-handler', () => ({
  GestureDetector: ({ children, gesture }) => {
    if (!gesture) throw new Error('GestureDetector must have a gesture prop provided.');
    return React.createElement('div', { 'data-gesture': 'pan' }, children);
  },
}));
vi.mock('react-native-safe-area-context', () => ({ useSafeAreaInsets: () => h.insets }));
vi.mock('./Button', () => ({ Button: ({ title }) => React.createElement('button', { type: 'button' }, title) }));
vi.mock('./Icon', () => ({ Icon: ({ name }) => React.createElement('span', { 'data-icon': name }) }));
vi.mock('./useSheetGesture', () => ({
  useSheetGesture: (open, onClose, offScreen) => {
    h.offScreen.push(offScreen);
    h.layout = h.layout ?? (() => {});
    return { gesture: {}, sheetStyle: {}, backdropStyle: {}, mounted: h.mounted ?? open, onSheetLayout: h.layout, lift: { value: h.lift ?? 1 }, backdrop: { value: h.backdrop ?? 1 } };
  },
}));

vi.mock('../lib/reduceMotion', () => ({ useReduceMotion: () => !!h.reduce }));
vi.mock('../theme/ThemeContext', () => ({
  useTheme: () => ({
    colors: { bgPane: '#fff', bgElev: '#f9f9f9', ink: '#000', ink3: '#666', ink4: '#999', selected: '#eee' },
    fonts: { sans: { medium: 'Geist_500Medium', semibold: 'Geist_600SemiBold' }, mono: 'GeistMono_400Regular' },
    fontSizes: scaleFontSizes(h.textScale ?? 1),
    shadow: h.shadow ?? { base: {} },
  }),
}));

import { PaneContext } from '../nav/PaneContext';
import { mobile, radii } from '../theme/tokens';
import { Sheet } from './Sheet';

function renderSheet(props) {
  h.offScreen.length = 0;
  return render(<Sheet open onClose={() => {}} title="Rename" {...props} />);
}

function renderInTwoPane() {
  h.offScreen.length = 0;
  return render(
    <PaneContext.Provider value={{ twoPane: true, side: 'detail' }}>
      <Sheet open onClose={() => {}} title="Rename" />
    </PaneContext.Provider>,
  );
}

const vstyles = (container) => [...container.querySelectorAll('[data-vstyle]')].map((n) => n.getAttribute('data-vstyle')).join('|');

const sheetStyleOf = (container) =>
  JSON.parse([...container.querySelectorAll('[data-style]')].at(-1).getAttribute('data-style'));

const backdropStyleOf = (container) =>
  JSON.parse(container.querySelector('[data-style]').getAttribute('data-style'));

beforeEach(() => {
  h.textScale = 1;
  h.window = { width: 834, height: 1194 };
  h.insets = { bottom: 0 };
  h.keyboard = {};
  h.mounted = null;
});

describe('Sheet viewport', () => {
  it('sends the sheet past the bottom of the current viewport when closing', () => {
    h.window = { width: 834, height: 1194 };
    renderSheet();
    expect(h.offScreen.at(-1)).toBe(1294);

    h.window = { width: 440, height: 956 };
    renderSheet();
    expect(h.offScreen.at(-1)).toBe(1056);
  });

  it('lets the device rotate while the sheet is open', () => {
    const { container } = renderSheet();
    expect(container.querySelector('[data-orientations]').getAttribute('data-orientations')).toBe(
      'portrait,landscape-left,landscape-right',
    );
  });
});

describe('Sheet wide form', () => {
  it('hands its measured height to the sheet gesture, so the screen behind steps back in step with it', () => {
    const { container } = renderSheet();
    expect(container.querySelectorAll('[data-layout="sheet"]')).toHaveLength(1);
    expect(JSON.parse(container.querySelector('[data-layout="sheet"]').getAttribute('data-style')).maxHeight).toBe('88%');
  });

  it('clips its content on an inner view with its corners, so the outer view keeps its shadow', () => {
    for (const [render_, corners] of [[renderSheet, { borderTopLeftRadius: radii.sheet, borderTopRightRadius: radii.sheet }], [renderInTwoPane, { borderRadius: radii.sheet }]]) {
      const { container, unmount } = render_();
      const outer = JSON.parse(container.querySelector('[data-layout="sheet"]').getAttribute('data-style'));
      expect(outer.overflow).toBeUndefined();
      const clip = JSON.parse(container.querySelector('[testID="sheet-clip"], [data-testid="sheet-clip"]').getAttribute('data-vstyle'));
      expect(clip).toMatchObject({ overflow: 'hidden', ...corners });
      unmount();
    }
  });

  it('lifts off the page as it rises and lowers as it is dragged: the shadow follows the sheet', () => {
    h.shadow = { sheet: { shadowOffset: { width: 0, height: -4 }, shadowOpacity: 0.1, elevation: 8 }, dialog: { shadowOffset: { width: 0, height: 12 }, shadowOpacity: 0.1, elevation: 8 }, popover: { shadowOffset: { width: 0, height: 12 }, shadowOpacity: 0.1, elevation: 8 } };
    try {
      h.lift = 0.5;
      let outer = JSON.parse(renderSheet().container.querySelector('[data-layout="sheet"]').getAttribute('data-style'));
      expect(outer).toMatchObject({ shadowOffset: { width: 0, height: -3 }, shadowOpacity: 0.1, elevation: 6 });
      cleanup();
      outer = JSON.parse(renderInTwoPane().container.querySelector('[data-layout="sheet"]').getAttribute('data-style'));
      expect(outer).toMatchObject({ shadowOffset: { width: 0, height: 7 }, shadowOpacity: 0.1 });
      expect(outer.elevation).toBeCloseTo(8 * 7 / 12, 6);
      cleanup();
      h.reduce = true;
      outer = JSON.parse(renderSheet().container.querySelector('[data-layout="sheet"]').getAttribute('data-style'));
      expect(outer).toMatchObject({ shadowOffset: { width: 0, height: -4 }, shadowOpacity: 0.1, elevation: 8 });
    } finally {
      h.shadow = null;
      h.lift = undefined;
      h.reduce = false;
    }
  });

  it('keeps the phone bottom-sheet form outside any pane provider', () => {
    const { container } = renderSheet();
    expect(sheetStyleOf(container)).toEqual({
      maxHeight: '88%',
      backgroundColor: '#f9f9f9',
      borderTopLeftRadius: radii.sheet,
      borderTopRightRadius: radii.sheet,
    });
  });

  it('becomes a centred capped dialog in two-pane mode', () => {
    const { container } = renderInTwoPane();
    expect(sheetStyleOf(container)).toEqual({
      maxHeight: '88%',
      backgroundColor: '#f9f9f9',
      borderTopLeftRadius: radii.sheet,
      borderTopRightRadius: radii.sheet,
      borderRadius: radii.sheet,
      alignSelf: 'center',
      width: '100%',
      maxWidth: 560,
    });
    expect(backdropStyleOf(container).justifyContent).toBe('center');
  });

  it('drops the grabber and the drag handle on the dialog and starts its header 16 pt down', () => {
    const { container } = renderInTwoPane();
    expect(vstyles(container)).not.toContain('"width":36');
    expect(container.querySelector('[data-gesture]')).toBeNull();
    expect(vstyles(container)).toContain('"paddingTop":16');
  });

  it('keeps the grabber and the drag handle on the phone sheet', () => {
    const { container } = renderSheet();
    expect(vstyles(container)).toContain('"width":36');
    expect(container.querySelector('[data-gesture]')).toBeTruthy();
  });

  it('floats the dialog clear of the home indicator without stacking the inset twice', () => {
    h.insets = { bottom: 34 };
    const { container } = renderInTwoPane();
    expect(sheetStyleOf(container).marginBottom).toBeUndefined();
    expect(backdropStyleOf(container).justifyContent).toBe('center');
  });
});

describe('Sheet keyboard', () => {
  const raise = (px) => act(() => h.keyboard.keyboardDidShow({ endCoordinates: { height: px } }));
  const drop = () => act(() => h.keyboard.keyboardDidHide());

  for (const [label, mount] of [['one pane', renderSheet], ['two panes', renderInTwoPane]]) {
    it(`lifts the sheet clear of the keyboard on ${label}`, () => {
      const { container } = mount();
      expect(backdropStyleOf(container).paddingBottom).toBe(0);

      raise(336);
      expect(backdropStyleOf(container).paddingBottom).toBe(336);

      drop();
      expect(backdropStyleOf(container).paddingBottom).toBe(0);
    });
  }

  it('subscribes on Did events so iOS commits the focus before the layout shifts', () => {
    renderSheet();
    expect(Object.keys(h.keyboard).sort()).toEqual(['keyboardDidHide', 'keyboardDidShow']);
  });
});

describe('Sheet dismissal contract', () => {
  const closeButton = () => screen.getByRole('button', { name: 'Close' });

  it('keeps the footer when a primary action is set', () => {
    renderSheet({
      primaryAction: [{ id: 'later', label: 'Not now', variant: 'ghost', onPress: () => {} }, { id: 'go', label: 'Enable', onPress: () => {} }],
      footer: React.createElement('span', null, 'fine print'),
    });
    expect(screen.getByRole('button', { name: 'Not now' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Enable' })).toBeTruthy();
    expect(screen.getByText('fine print')).toBeTruthy();
  });

  it('a non-dismissible sheet ignores the backdrop but still closes from its icon', () => {
    const onClose = vi.fn();
    h.offScreen.length = 0;
    render(<Sheet open onClose={onClose} title="Allow?" dismissible={false} />);
    const backdrop = screen.getAllByRole('button')[0];
    backdrop.click();
    expect(onClose).not.toHaveBeenCalled();
    closeButton().click();
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('dismisses through an icon, never the word Cancel', () => {
    renderSheet();
    expect(closeButton().querySelector('[data-icon]').getAttribute('data-icon')).toBe('x');
    expect(screen.queryByText('Cancel')).toBeNull();
  });

  it('names the icon for a screen reader and spells out the swipe it stands for', () => {
    renderSheet();
    expect(closeButton().getAttribute('data-hint')).toMatch(/swipe/i);
  });

  it('holds the close control at the touch floor', () => {
    renderSheet();
    const tap = JSON.parse(closeButton().getAttribute('data-tap'));
    expect(tap.width).toBe(mobile.tap);
    expect(tap.height).toBe(mobile.tap);
  });

  it('keeps the close control on a sheet that hides its title', () => {
    renderSheet({ hideHeader: true, title: undefined });
    expect(closeButton()).toBeTruthy();
    expect(screen.queryByText('Rename')).toBeNull();
  });

  it('routes the close icon and the backdrop to the same handler', () => {
    const closes = [];
    h.offScreen.length = 0;
    const { container } = render(<Sheet open onClose={() => closes.push('x')} title="Rename" />);
    closeButton().click();
    container.querySelectorAll('button')[0].click();
    expect(closes.length).toBe(2);
  });

  it('wraps the header in the pan detector so swipe-down starts on the grabber', () => {
    const { container } = renderSheet();
    const pan = container.querySelector('[data-gesture="pan"]');
    expect(pan.contains(closeButton())).toBe(true);
  });
});

describe('Sheet exit', () => {
  it('keeps rendering what it showed while it animates out, after the consumer clears the target', () => {
    h.offScreen.length = 0;
    const { rerender } = render(
      <Sheet open onClose={() => {}} title="MCP · fs" subtitle="npx fs">
        <span>server detail</span>
      </Sheet>,
    );
    expect(screen.getByText('MCP · fs')).toBeTruthy();

    h.mounted = true;
    rerender(<Sheet open={false} onClose={() => {}} title="" subtitle="" />);

    expect(screen.getByText('MCP · fs')).toBeTruthy();
    expect(screen.getByText('npx fs')).toBeTruthy();
    expect(screen.getByText('server detail')).toBeTruthy();
  });

  it('keeps the footer action rendered through the exit instead of collapsing the sheet', () => {
    h.offScreen.length = 0;
    const { rerender } = render(
      <Sheet open onClose={() => {}} title="MCP · fs" primaryAction={{ label: 'Remove server' }} />,
    );
    h.mounted = true;
    rerender(<Sheet open={false} onClose={() => {}} title="" primaryAction={undefined} />);
    expect(screen.getByText('Remove server')).toBeTruthy();
  });

  it('stops taking taps the moment it starts leaving', () => {
    h.offScreen.length = 0;
    const { container, rerender } = render(<Sheet open onClose={() => {}} title="Rename" />);
    expect(container.querySelector('[data-pe]').getAttribute('data-pe')).toBe('auto');
    h.mounted = true;
    rerender(<Sheet open={false} onClose={() => {}} title="Rename" />);
    expect(container.querySelector('[data-pe]').getAttribute('data-pe')).toBe('none');
  });

  it('drops the surface once the exit is over', () => {
    h.offScreen.length = 0;
    const { container, rerender } = render(<Sheet open onClose={() => {}} title="Rename" />);
    h.mounted = false;
    rerender(<Sheet open={false} onClose={() => {}} title="Rename" />);
    expect(container.querySelector('[data-orientations]')).toBeNull();
  });
});


describe('dialog title role', () => {
  it('uses the same title size and scales it with the text preference', () => {
    const { rerender } = render(<Sheet open onClose={() => {}} title="Preferences" />);
    const titleStyle = () => JSON.parse(screen.getByText('Preferences').getAttribute('data-text-style'));
    expect(titleStyle().fontSize).toBe(20);
    expect(titleStyle().lineHeight).toBeCloseTo(26);
    h.textScale = 1.3;
    rerender(<Sheet open onClose={() => {}} title="Preferences" />);
    expect(titleStyle().fontSize).toBe(26);
    expect(titleStyle().lineHeight).toBeCloseTo(33.8);
  });
});
