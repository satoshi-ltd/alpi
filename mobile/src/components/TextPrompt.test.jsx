import React from 'react';
import { describe, it, expect, vi, afterEach } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';

const keyboard = vi.hoisted(() => ({ dismissed: 0 }));
const motion = vi.hoisted(() => ({ reduce: false }));
vi.mock('../lib/reduceMotion', () => ({ useReduceMotion: () => motion.reduce }));

vi.mock('react-native', () => {
  const R = require('react');
  const host = (tag) => ({ children, onPress, onChangeText, onSubmitEditing, value, ...rest }) =>
    R.createElement(tag, {
      ...rest,
      value,
      onClick: onPress ? (e) => { e.stopPropagation(); onPress(e); } : undefined,
      onChange: onChangeText ? (e) => onChangeText(e.target.value) : undefined,
      onKeyDown: onSubmitEditing ? (e) => { if (e.key === 'Enter') onSubmitEditing(); } : undefined,
    }, children);
  return {
    Keyboard: { addListener: () => ({ remove() {} }), dismiss: () => { keyboard.dismissed += 1; } },
    Modal: ({ visible, children }) => (visible ? R.createElement('div', { 'data-modal': 'true' }, children) : null),
    Pressable: host('div'),
    Text: host('span'),
    TextInput: host('input'),
    View: host('div'),
  };
});
vi.mock('../theme/ThemeContext', () => ({
  useTheme: () => ({
    shadow: { base: {}, dialog: { shadowOffset: { width: 0, height: 12 }, shadowOpacity: 0.1, elevation: 8 } },
    colors: { bgPane: '#fff', ink: '#000', ink3: '#333', ink4: '#444', field: '#eee', line2: '#ddd' },
    fonts: { mono: 'mono', sans: { semibold: 'sans-semibold' } },
    fontSizes: { xs: 11, md: 15, lg: 18 },
  }),
}));
vi.mock('../theme/tokens', () => ({
  radii: { xs: 4, xl: 12 },
  veil: () => 'rgba(255,255,255,0.72)',
  space: { s1: 4, s3: 8, s5: 12, s7: 16, s9: 24 },
  tracking: { snug: -0.005 },
  typography: { dialogTitle: { size: 'lg' } },
}));
vi.mock('./Button', () => ({
  Button: ({ title, onPress, disabled }) =>
    React.createElement('button', { onClick: disabled ? undefined : onPress, disabled }, title),
}));

vi.mock('../lib/lift', async (load) => {
  const real = await load();
  return { ...real, liftShadow: vi.fn((preset, lift) => ({ lifted: lift, from: preset })) };
});

import { TextPrompt } from './TextPrompt';
import { liftShadow } from '../lib/lift';
import { state } from '../../tests/mocks/reanimated.js';
import { EXIT_SPRING, SURFACE_SPRING } from '../lib/springs';

afterEach(cleanup);

describe('TextPrompt', () => {
  it('submits the trimmed value and stays disabled while the name is empty or unchanged', () => {
    const onSubmit = vi.fn();
    render(<TextPrompt open title="Rename" initialValue="casa" onSubmit={onSubmit} onClose={() => {}} />);
    const save = screen.getByText('Save');
    expect(save.disabled).toBe(true);
    const input = screen.getByDisplayValue('casa');
    fireEvent.change(input, { target: { value: '   ' } });
    expect(screen.getByText('Save').disabled).toBe(true);
    fireEvent.change(input, { target: { value: '  macbook-pro  ' } });
    expect(screen.getByText('Save').disabled).toBe(false);
    fireEvent.click(screen.getByText('Save'));
    expect(onSubmit).toHaveBeenCalledWith('macbook-pro');
  });

  it('renders nothing while closed and cancels through onClose', () => {
    const onClose = vi.fn();
    const { rerender } = render(<TextPrompt open={false} title="Rename" initialValue="casa" onClose={onClose} />);
    expect(screen.queryByText('Rename')).toBeNull();
    rerender(<TextPrompt open title="Rename" initialValue="casa" onClose={onClose} />);
    fireEvent.click(screen.getByText('Cancel'));
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('lets a value be cleared when empty is meaningful', () => {
    const onSubmit = vi.fn();
    render(<TextPrompt open onClose={() => {}} title="Concurrency" initialValue="3" allowEmpty onSubmit={onSubmit} />);
    fireEvent.change(screen.getByRole('textbox'), { target: { value: '' } });
    fireEvent.click(screen.getByText('Save'));
    expect(onSubmit).toHaveBeenCalledWith('');
  });
});

describe('TextPrompt motion', () => {
  const props = { title: 'Rename', initialValue: 'casa', onClose: () => {}, onSubmit: () => {} };

  it('rises on the surface spring like every dialog, lifting its shadow a little behind the fade', () => {
    state.timings.length = 0;
    liftShadow.mockClear();
    const { rerender } = render(<TextPrompt open {...props} />);
    expect(state.timings.filter((t) => t.spring === SURFACE_SPRING).map((t) => t.to)).toEqual([1, 1]);
    rerender(<TextPrompt open {...props} />);
    expect(liftShadow).toHaveBeenLastCalledWith({ shadowOffset: { width: 0, height: 12 }, shadowOpacity: 0.1, elevation: 8 }, 1);
  });

  it('leaves on the exit spring, lying its shadow down first, and unmounts only once the spring settles', () => {
    state.hold = true;
    state.pending.length = 0;
    try {
      const { rerender } = render(<TextPrompt open {...props} />);
      state.pending.length = 0;
      rerender(<TextPrompt open={false} {...props} />);
      expect(state.timings.at(-2)).toEqual({ to: 0, spring: EXIT_SPRING });
      expect(screen.getByText('Rename')).toBeTruthy();
      rerender(<TextPrompt open={false} {...props} />);
      expect(liftShadow.mock.calls.at(-1)[1]).toBe(0);
      act(() => state.pending.splice(0).forEach((done) => done(true)));
      expect(screen.queryByText('Rename')).toBeNull();
    } finally {
      state.hold = false;
    }
  });
});

describe('TextPrompt while it leaves', () => {
  const props = { title: 'Rename', initialValue: 'casa', onClose: () => {} };

  it('puts the keyboard away and takes no submit once cancelled, even from the keyboard', () => {
    state.hold = true;
    keyboard.dismissed = 0;
    const onSubmit = vi.fn();
    try {
      const { rerender, container } = render(<TextPrompt open {...props} onSubmit={onSubmit} />);
      expect(keyboard.dismissed).toBe(0);
      fireEvent.change(container.querySelector('input'), { target: { value: 'atlas' } });
      rerender(<TextPrompt open={false} {...props} onSubmit={onSubmit} />);
      expect(keyboard.dismissed).toBe(1);
      const input = container.querySelector('input');
      fireEvent.keyDown(input, { key: 'Enter' });
      fireEvent.click(screen.getByText('Save'));
      expect(onSubmit).not.toHaveBeenCalled();
    } finally {
      state.hold = false;
      state.pending.length = 0;
    }
  });

  it('takes focus back when reopened before its exit has finished', () => {
    state.hold = true;
    try {
      const { rerender, container } = render(<TextPrompt open {...props} onSubmit={() => {}} />);
      const field = container.querySelector('input');
      field.blur();
      rerender(<TextPrompt open={false} {...props} onSubmit={() => {}} />);
      expect(document.activeElement).not.toBe(field);
      rerender(<TextPrompt open {...props} onSubmit={() => {}} />);
      expect(document.activeElement).toBe(container.querySelector('input'));
    } finally {
      state.hold = false;
      state.pending.length = 0;
    }
  });

  it('leaves another field’s keyboard alone when it mounts closed', () => {
    keyboard.dismissed = 0;
    render(<TextPrompt open={false} {...props} onSubmit={() => {}} />);
    expect(keyboard.dismissed).toBe(0);
  });

  it('follows the app’s reduce-motion setting: shown and gone at once, with no spring', () => {
    motion.reduce = true;
    state.timings.length = 0;
    try {
      const { rerender } = render(<TextPrompt open {...props} onSubmit={() => {}} />);
      expect(screen.getByText('Rename')).toBeTruthy();
      rerender(<TextPrompt open={false} {...props} onSubmit={() => {}} />);
      expect(screen.queryByText('Rename')).toBeNull();
      expect(state.timings.filter((t) => t.spring)).toEqual([]);
    } finally {
      motion.reduce = false;
    }
  });
});
