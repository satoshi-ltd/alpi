import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';

afterEach(cleanup);

const haptics = vi.hoisted(() => ({ warning: vi.fn() }));
vi.mock('../../lib/haptics', () => haptics);

const { fontOf } = vi.hoisted(() => ({
  fontOf: (style) => [style].flat(Infinity).filter(Boolean).reduce((f, s) => s.fontFamily ?? f, null),
}));

vi.mock('react-native', () => {
  const View = ({ children, style, ...p }) => React.createElement('div', p, children);
  const Text = ({ children, style, ...p }) =>
    React.createElement('span', { ...p, 'data-font': fontOf(style) }, children);
  const Pressable = ({ children, onPress, disabled, hitSlop, style, ...p }) =>
    React.createElement('button', { type: 'button', onClick: onPress, disabled, ...p }, children);
  const TextInput = ({ style, ...p }) => React.createElement('input', {});
  const ScrollView = ({ children, contentContainerStyle, keyboardShouldPersistTaps }) => React.createElement('div', { 'data-scroll': keyboardShouldPersistTaps ?? 'never' }, children);
  return { View, Text, TextInput, Pressable, ScrollView };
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

const ask = vi.hoisted(() => ({ profile: null }));
vi.mock('../../hooks/useDaemonData', () => ({ useProfileSummaries: () => ({ data: { profiles: [{ name: 'doc', shape: 'heart', accent: '#f36a8a' }] } }) }));
vi.mock('../../components/Fold', () => ({ Fold: ({ shape, state }) => React.createElement('span', { 'data-shape': shape ?? 'none', 'data-state': state ?? '' }) }));
vi.mock('../../components/Icon', () => ({ Icon: ({ name }) => React.createElement('span', { 'data-icon': name }) }));
vi.mock('../../components/Sheet', () => ({
  Sheet: ({ open, children, dismissible }) => (open ? React.createElement('div', { 'data-sheet': 'true', 'data-dismissible': String(dismissible ?? true) }, children) : null),
}));
vi.mock('./useClarificationQueue', () => ({
  useClarificationQueue: () => ({
    current: {
      request_id: 'r1',
      profile: ask.profile,
      question: 'Which hotels ship first?',
      multi: true,
      choices: [{ label: 'roma' }, { label: 'lisboa' }],
    },
    busy: false,
    error: null,
    respond: vi.fn(),
    cancel: vi.fn(),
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

describe('ClarificationSheet feel', () => {
  it('buzzes a warning once when a question opens the sheet', () => {
    haptics.warning.mockClear();
    const { rerender } = render(<ClarificationSheet />);
    rerender(<ClarificationSheet />);
    expect(haptics.warning).toHaveBeenCalledTimes(1);
  });
});
