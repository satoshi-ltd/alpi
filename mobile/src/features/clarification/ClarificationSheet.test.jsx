import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';

afterEach(cleanup);

const haptics = vi.hoisted(() => ({ warning: vi.fn() }));
vi.mock('../../lib/haptics', () => haptics);

const guard = vi.hoisted(() => ({ on: false }));
vi.mock('../../../../common/approval.mjs', async (load) => {
  const real = await load();
  return { ...real, justShown: (...args) => guard.on && real.justShown(...args) };
});

const { fontOf } = vi.hoisted(() => ({
  fontOf: (style) => [style].flat(Infinity).filter(Boolean).reduce((f, s) => s.fontFamily ?? f, null),
}));

vi.mock('react-native', () => {
  const View = ({ children, style, ...p }) => React.createElement('div', p, children);
  const Text = ({ children, style, ...p }) =>
    React.createElement('span', { ...p, 'data-font': fontOf(style) }, children);
  const Pressable = ({ children, onPress, disabled, hitSlop, style, ...p }) =>
    React.createElement('button', { type: 'button', onClick: onPress, disabled, ...p }, children);
  const TextInput = ({ style, value, onChangeText, placeholder }) => React.createElement('input', { value, placeholder, onChange: (e) => onChangeText?.(e.target.value) });
  const ScrollView = ({ children, contentContainerStyle, keyboardShouldPersistTaps }) => React.createElement('div', { 'data-scroll': keyboardShouldPersistTaps ?? 'never' }, children);
  return { View, Text, TextInput, Pressable, ScrollView, StyleSheet: { create: (x) => x } };
});

vi.mock('../../theme/ThemeContext', async () => {
  const tokens = await import('../../theme/tokens');
  return {
    useTheme: () => ({
      colors: { ink: '#000', ink2: '#333', ink3: '#666', line: '#ddd', field: '#fafafa', danger: '#f00' },
      fonts: {
        sans: { regular: 'Geist_400Regular', medium: 'Geist_500Medium', bold: 'Geist_700Bold' },
        mono: 'GeistMono_400Regular',
      },
      fontSizes: tokens.fontSizes,
    }),
  };
});

const ask = vi.hoisted(() => ({ profile: null, extra: {}, cancel: vi.fn(), later: vi.fn(), respond: vi.fn() }));
vi.mock('../../hooks/useDaemonData', () => ({ useProfileSummaries: () => ({ data: { profiles: [{ name: 'doc', shape: 'heart', accent: '#f36a8a' }] } }) }));
vi.mock('../../components/Fold', () => ({ Fold: ({ shape, state }) => React.createElement('span', { 'data-shape': shape ?? 'none', 'data-state': state ?? '' }) }));
vi.mock('../../components/Icon', () => ({ Icon: ({ name }) => React.createElement('span', { 'data-icon': name }) }));
vi.mock('../../components/Button', () => ({ Button: ({ title, onPress, disabled }) => React.createElement('button', { type: 'button', onClick: onPress, disabled }, title) }));
vi.mock('../../components/Sheet', () => ({
  Sheet: ({ open, children, onClose, dismissible }) => (open ? React.createElement('div', { 'data-sheet': 'true', 'data-dismissible': String(dismissible ?? true) }, React.createElement('button', { type: 'button', onClick: onClose }, 'close'), children) : null),
}));
vi.mock('./useClarificationQueue', () => ({
  useClarificationQueue: () => ({
    current: {
      request_id: 'r1',
      profile: ask.profile,
      question: 'Which hotels ship first?',
      multi: true,
      choices: [{ label: 'roma' }, { label: 'lisboa' }],
      ...ask.extra,
    },
    busy: false,
    error: null,
    respond: ask.respond,
    cancel: ask.cancel,
    later: ask.later,
  }),
}));

import { ClarificationSheet } from './ClarificationSheet';

describe("ClarificationSheet asker's mark", () => {
  afterEach(() => { ask.profile = null; });

  it('names the asking profile with its mark in needs', () => {
    ask.profile = 'doc';
    const { container } = render(<ClarificationSheet />);
    const mark = container.querySelector('[data-shape]');
    expect(mark.getAttribute('data-shape')).toBe('heart');
    expect(mark.getAttribute('data-state')).toBe('needs');
    expect(screen.getByText('doc')).toBeTruthy();
  });

  it('shows no mark when the request names no profile', () => {
    const { container } = render(<ClarificationSheet />);
    expect(container.querySelector('[data-shape]')).toBeNull();
  });
});

describe('ClarificationSheet typography', () => {
  it('draws the checked tick in a theme font', () => {
    render(<ClarificationSheet />);
    expect(screen.queryByText('✓')).toBeNull();
    fireEvent.click(screen.getByText('roma').closest('button'));
    expect(screen.getByText('✓').getAttribute('data-font')).toBe('Geist_400Regular');
  });

  it('keeps the question and its choices on their own tokens', () => {
    render(<ClarificationSheet />);
    expect(screen.getByText('Which hotels ship first?').getAttribute('data-font')).toBe('Geist_700Bold');
    expect(screen.getByText('lisboa').getAttribute('data-font')).toBe('Geist_400Regular');
  });
});

describe('ClarificationSheet dismissal contract', () => {
  it('words no Cancel in its header — the sheet close icon owns dismissal', () => {
    render(<ClarificationSheet />);
    expect(screen.queryByText('Cancel')).toBeNull();
  });

  it('keeps the choices as the only worded actions', () => {
    render(<ClarificationSheet />);
    expect(screen.getByText('roma')).toBeTruthy();
    expect(screen.getByText('lisboa')).toBeTruthy();
  });

  it('cannot be swiped or tapped away: a stray gesture is not an answer', () => {
    const { container } = render(<ClarificationSheet />);
    expect(container.querySelector('[data-sheet]').getAttribute('data-dismissible')).toBe('false');
  });
});

describe('ClarificationSheet for a paused job', () => {
  const wait = { parked: true, job_title: 'Morning brief', askedAt: Date.now() - 3_600_000, deadline: Date.now() + 1000 };
  afterEach(() => { ask.profile = null; ask.extra = {}; });

  it('says which job waits and what an answer starts', () => {
    ask.profile = 'doc';
    ask.extra = wait;
    render(<ClarificationSheet />);
    expect(screen.getByText('paused in Morning brief')).toBeTruthy();
    expect(screen.getByText(/Your answer starts one more run of Morning brief\./)).toBeTruthy();
    expect(screen.queryByText(/auto-cancel/)).toBeNull();
  });

  it('answers nothing when it is closed or left for later, and skips only when told to', () => {
    ask.extra = wait;
    haptics.warning.mockClear();
    const { container } = render(<ClarificationSheet />);
    expect(container.querySelector('[data-sheet]').getAttribute('data-dismissible')).toBe('true');
    fireEvent.click(screen.getByText('close'));
    fireEvent.click(screen.getByText('Decide later'));
    expect(ask.later).toHaveBeenCalledTimes(2);
    expect(ask.cancel).not.toHaveBeenCalled();
    fireEvent.click(screen.getByText('Skip'));
    expect(ask.cancel).toHaveBeenCalledTimes(1);
    expect(haptics.warning).not.toHaveBeenCalled();
  });
});

describe('ClarificationSheet when a live question takes the place of a paused one', () => {
  afterEach(() => { ask.extra = {}; guard.on = false; });

  it('takes no answer in its first moments', () => {
    guard.on = true;
    ask.respond.mockClear();
    ask.cancel.mockClear();
    ask.extra = { request_id: 'p1', parked: true, multi: false };
    const { rerender } = render(<ClarificationSheet />);
    ask.extra = { multi: false };
    rerender(<ClarificationSheet />);
    fireEvent.click(screen.getByText('close'));
    fireEvent.click(screen.getByText('roma').closest('button'));
    expect(ask.cancel).not.toHaveBeenCalled();
    expect(ask.respond).not.toHaveBeenCalled();
  });

  it('keeps what was typed for the paused one', () => {
    ask.extra = { request_id: 'p1', parked: true, multi: false, allow_other: true };
    const { rerender } = render(<ClarificationSheet />);
    fireEvent.click(screen.getByText('Type your own…').closest('button'));
    fireEvent.change(screen.getByPlaceholderText('Type your answer…'), { target: { value: 'both, in March' } });
    ask.extra = { multi: false, allow_other: true };
    rerender(<ClarificationSheet />);
    expect(screen.queryByPlaceholderText('Type your answer…')).toBeNull();
    ask.extra = { request_id: 'p1', parked: true, multi: false, allow_other: true };
    rerender(<ClarificationSheet />);
    expect(screen.getByPlaceholderText('Type your answer…').value).toBe('both, in March');
  });
});

describe('ClarificationSheet feel', () => {
  it('buzzes a warning once when a question opens the sheet', () => {
    haptics.warning.mockClear();
    const { rerender } = render(<ClarificationSheet />);
    rerender(<ClarificationSheet />);
    expect(haptics.warning).toHaveBeenCalledTimes(1);
  });
});
