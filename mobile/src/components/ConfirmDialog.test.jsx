import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render, screen } from '@testing-library/react';

afterEach(cleanup);

const h = vi.hoisted(() => ({ calls: [], hold: true, pending: [], reduce: false }));
vi.mock('../lib/reduceMotion', () => ({ useReduceMotion: () => h.reduce }));

vi.mock('react-native', () => {
  const View = ({ children, style, ...p }) => React.createElement('div', p, children);
  const Text = ({ children, style, ...p }) => React.createElement('span', p, children);
  const Pressable = ({ children, onPress, style, accessibilityLabel, ...p }) =>
    React.createElement('div', { onClick: onPress, 'aria-label': accessibilityLabel }, children);
  const TextInput = ({ style, placeholderTextColor }) => React.createElement('input', { 'data-placeholder-color': placeholderTextColor });
  const Modal = ({ children, visible, supportedOrientations }) =>
    visible
      ? React.createElement('div', { 'data-orientations': (supportedOrientations ?? []).join(',') }, children)
      : null;
  const ScrollView = ({ children, keyboardShouldPersistTaps }) => React.createElement('div', { 'data-scroll': 'true', 'data-persist': keyboardShouldPersistTaps }, children);
  const Keyboard = { addListener: () => ({ remove() {} }) };
  return { Keyboard, Modal, Pressable, ScrollView, Text, TextInput, View };
});

vi.mock('react-native-reanimated', () => ({
  default: {
    View: ({ children, pointerEvents, style }) =>
      React.createElement('div', {
        'data-pe': pointerEvents ?? '',
        'data-shadow': [style].flat().find((x) => x?.shadowColor)?.shadowColor ?? '',
        'data-lifted': JSON.stringify(Object.assign({}, ...[style].flat().filter(Boolean).map(({ shadowOffset, shadowOpacity, elevation }) => JSON.parse(JSON.stringify({ shadowOffset, shadowOpacity, elevation })))))
      }, children),
  },
  Easing: { bezier: (...points) => `bezier(${points.join(',')})` },
  useAnimatedStyle: (fn) => fn(),
  useSharedValue: (initial) => React.useRef({ value: initial }).current,
  withSpring: (toValue, config, done) => {
    h.calls.push({ to: toValue, config });
    if (done && h.hold) h.pending.push(done);
    else done?.(true);
    return toValue;
  },
}));

vi.mock('react-native-worklets', () => ({ scheduleOnRN: (fn, ...args) => fn(...args) }));

vi.mock('../lib/haptics', () => ({ selection: vi.fn(), warning: vi.fn(), tap: vi.fn(), success: vi.fn() }));
vi.mock('./Button', () => ({ Button: ({ title, disabled, variant }) => React.createElement('button', { type: 'button', disabled, 'data-variant': variant ?? 'primary' }, title) }));

vi.mock('../theme/ThemeContext', () => ({
  useTheme: () => ({
    colors: { bgPane: '#fff', field: '#fafafa', ink: '#000', ink2: '#333', ink3: '#666', ink4: '#999', line2: '#eee', danger: '#f00' },
    fonts: { sans: { regular: 'Geist_400Regular', semibold: 'Geist_600SemiBold' }, mono: 'GeistMono_400Regular', monoMedium: 'GeistMono_500Medium' },
    fontSizes: { xs: 11, sm: 12, md: 14, xl: 18 },
    shadow: { dialog: { shadowColor: '#token-shadow', shadowRadius: 24, shadowOffset: { width: 0, height: 12 }, shadowOpacity: 0.1, elevation: 8 } },
  }),
}));

import { ConfirmDialog } from './ConfirmDialog';
import { EXIT_SPRING, SURFACE_SPRING } from '../lib/springs';

describe('ConfirmDialog lift', () => {
  it('lifts off the page with its fade and lies down before it fades out, keeping the tint as desktop does', () => {
    const props = { onClose: () => {}, title: 'Delete profile', body: 'This is permanent.', expected: 'roma' };
    const lifted = (container) => JSON.parse(container.querySelector('[data-shadow="#token-shadow"]').getAttribute('data-lifted'));
    const { container, rerender } = render(<ConfirmDialog open {...props} />);
    expect(lifted(container)).toMatchObject({ shadowOffset: { width: 0, height: 2 }, shadowOpacity: 0.1 });
    expect(lifted(container).elevation).toBeCloseTo(8 * 2 / 12, 6);
    rerender(<ConfirmDialog open {...props} />);
    expect(lifted(container)).toEqual({ shadowOffset: { width: 0, height: 12 }, shadowOpacity: 0.1, elevation: 8 });
    rerender(<ConfirmDialog open={false} {...props} />);
    rerender(<ConfirmDialog open={false} {...props} />);
    expect(lifted(container)).toMatchObject({ shadowOffset: { width: 0, height: 2 }, shadowOpacity: 0.1 });
  });
});

describe('ConfirmDialog under the app’s reduce-motion setting', () => {
  it('shows and goes at once with the full float, without a spring', () => {
    h.reduce = true;
    h.calls.length = 0;
    try {
      const props = { onClose: () => {}, title: 'Delete profile', body: 'This is permanent.', expected: 'roma' };
      const { container, rerender } = render(<ConfirmDialog open {...props} />);
      rerender(<ConfirmDialog open {...props} />);
      expect(JSON.parse(container.querySelector('[data-shadow="#token-shadow"]').getAttribute('data-lifted'))).toEqual({ shadowOffset: { width: 0, height: 12 }, shadowOpacity: 0.1, elevation: 8 });
      rerender(<ConfirmDialog open={false} {...props} />);
      expect(container.querySelector('[data-shadow="#token-shadow"]')).toBeNull();
      expect(h.calls).toEqual([]);
    } finally {
      h.reduce = false;
    }
  });
});

describe('ConfirmDialog rotation', () => {
  it('lets the device rotate while the dialog is open', () => {
    const { container } = render(
      <ConfirmDialog open onClose={() => {}} title="Delete profile" body="This is permanent." expected="roma" />,
    );
    expect(container.querySelector('[data-orientations]').getAttribute('data-orientations')).toBe(
      'portrait,landscape-left,landscape-right',
    );
  });
});

describe('ConfirmDialog on a short screen', () => {
  it('scrolls its body and keeps taps working under the keyboard, so the buttons never clip', () => {
    const { container } = render(<ConfirmDialog open onClose={() => {}} title="Delete profile" body="Permanent." expected="roma" />);
    const scroll = container.querySelector('[data-scroll="true"]');
    expect(scroll).toBeTruthy();
    expect(scroll.getAttribute('data-persist')).toBe('handled');
    expect(scroll.textContent).toContain('Delete');
    expect(scroll.textContent).toContain('Cancel');
  });
});

describe('ConfirmDialog elevation', () => {
  it('casts the theme shadow, not a literal one', () => {
    const { container } = render(<ConfirmDialog open onClose={() => {}} title="Delete profile" body="Permanent." expected="roma" />);
    expect(container.querySelector('[data-shadow="#token-shadow"]')).toBeTruthy();
    expect(container.querySelector('[data-shadow="#000"]')).toBeNull();
  });
});

describe('ConfirmDialog dismissal contract', () => {
  it('keeps a worded Cancel — here the two buttons are real alternatives, not a dismissal', () => {
    render(<ConfirmDialog open onClose={() => {}} title="Delete profile" body="Permanent." expected="roma" />);
    expect(screen.getByText('Cancel')).toBeTruthy();
    expect(screen.getByText('Delete')).toBeTruthy();
  });

  it('is the one surface with no icon close — Cancel already carries the choice', () => {
    render(<ConfirmDialog open onClose={() => {}} title="Delete profile" body="Permanent." expected="roma" />);
    expect(screen.queryByLabelText('Close')).toBeNull();
  });
});

describe('ConfirmDialog exit', () => {
  it('rises from 94 % on the surface spring and leaves on the exit spring', () => {
    h.calls.length = 0;
    const { rerender } = render(
      <ConfirmDialog open onClose={() => {}} title="Delete profile" body="Permanent." expected="roma" />,
    );
    expect(h.calls.map((c) => c.config)).toEqual([SURFACE_SPRING, SURFACE_SPRING]);
    h.calls.length = 0;
    rerender(<ConfirmDialog open={false} onClose={() => {}} title="Delete profile" body="Permanent." expected="roma" />);
    expect(h.calls.map((c) => c.config)).toEqual([EXIT_SPRING, EXIT_SPRING]);
    expect(h.calls.map((c) => c.to)).toEqual([0, 0.94]);
  });

  it('stays on screen when reopened before a late exit callback lands', () => {
    const { rerender, container } = render(
      <ConfirmDialog open onClose={() => {}} title="Delete profile" body="Permanent." expected="roma" />,
    );
    h.pending.length = 0;
    rerender(<ConfirmDialog open={false} onClose={() => {}} title="Delete profile" body="Permanent." expected="roma" />);
    const exiting = h.pending.splice(0);
    rerender(<ConfirmDialog open onClose={() => {}} title="Delete profile" body="Permanent." expected="roma" />);
    act(() => { for (const done of exiting) done(true); });
    expect(container.textContent).toContain('Delete profile');
  });

  it('stays on screen until the exit spring settles', () => {
    h.hold = true;
    const { rerender, container } = render(
      <ConfirmDialog open onClose={() => {}} title="Delete profile" body="Permanent." expected="roma" />,
    );
    h.pending.length = 0;
    rerender(<ConfirmDialog open={false} onClose={() => {}} title="Delete profile" body="Permanent." expected="roma" />);
    expect(container.textContent).toContain('Delete profile');
    act(() => { for (const done of h.pending.splice(0)) done(true); });
    expect(container.textContent).not.toContain('Delete profile');
  });

  it('holds the copy it was showing while it animates out', () => {
    const { rerender } = render(
      <ConfirmDialog open onClose={() => {}} title="Forget casa" body="Removes the token." expected="casa" confirmLabel="Forget daemon" />,
    );
    rerender(<ConfirmDialog open={false} onClose={() => {}} title="Forget " body={null} expected="" confirmLabel="Forget daemon" />);

    expect(screen.getByText('Forget casa')).toBeTruthy();
    expect(screen.getByText('Removes the token.')).toBeTruthy();
    expect(screen.getByText('casa')).toBeTruthy();
  });

  it('stops taking taps the moment it starts leaving', () => {
    const { container, rerender } = render(
      <ConfirmDialog open onClose={() => {}} title="Delete profile" body="Permanent." expected="roma" />,
    );
    expect([...container.querySelectorAll('[data-pe]')].map((n) => n.getAttribute('data-pe'))).toContain('auto');
    rerender(<ConfirmDialog open={false} onClose={() => {}} title="Delete profile" body="Permanent." expected="roma" />);
    expect([...container.querySelectorAll('[data-pe]')].map((n) => n.getAttribute('data-pe'))).toContain('none');
  });

  it('offers a plain neutral confirm for reversible actions: no typing, no red', () => {
    render(<ConfirmDialog open onClose={() => {}} title="Promote to admin" body="ok" confirmLabel="Promote" tone="neutral" typed={false} onConfirm={() => {}} />);
    expect(screen.queryByText(/to confirm/)).toBeNull();
    const btn = screen.getByText('Promote');
    expect(btn.disabled).toBe(false);
    expect(btn.getAttribute('data-variant')).toBe('primary');
  });
});


describe('ConfirmDialog contract', () => {
  it('asks for a typed word only when one is expected, in the readable placeholder ink', () => {
    const { container, rerender } = render(<ConfirmDialog open onClose={() => {}} title="Delete" body="Gone." expected="roma" />);
    expect(container.querySelector('input').getAttribute('data-placeholder-color')).toBe('#666');
    expect(screen.getByText(/to confirm/)).toBeTruthy();
    rerender(<ConfirmDialog open onClose={() => {}} title="Discard changes?" body="Unsaved edits." confirmLabel="Discard" />);
    expect(container.querySelector('input')).toBeNull();
    expect(screen.queryByText(/to confirm/)).toBeNull();
  });

  it('gives the primary the danger variant and a worded cancel', () => {
    render(<ConfirmDialog open onClose={() => {}} title="Discard changes?" body="Unsaved." confirmLabel="Discard" cancelLabel="Keep editing" />);
    expect(screen.getByText('Discard').getAttribute('data-variant')).toBe('danger');
    expect(screen.getByText('Keep editing')).toBeTruthy();
  });

  it('shows a secondary third action only when one is given', () => {
    const { rerender } = render(<ConfirmDialog open onClose={() => {}} title="Changed elsewhere" body="x" typed={false} confirmLabel="Overwrite" alternateLabel="Reload (discard)" />);
    expect(screen.getByText('Reload (discard)').getAttribute('data-variant')).toBe('secondary');
    rerender(<ConfirmDialog open onClose={() => {}} title="Changed elsewhere" body="x" typed={false} confirmLabel="Overwrite" />);
    expect(screen.queryByText('Reload (discard)')).toBeNull();
  });
});
