import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

vi.mock('react-native', () => ({
  View: ({ children }) => React.createElement('div', {}, children),
  Text: ({ children }) => React.createElement('span', {}, children),
}));
vi.mock('./Pressable', () => ({
  Pressable: ({ children, onPress, accessibilityLabel }) => React.createElement('button', { type: 'button', 'aria-label': accessibilityLabel, onClick: onPress }, children),
}));
vi.mock('../theme/ThemeContext', () => ({ useTheme: () => ({ colors: { ink3: '#666' }, fonts: { sans: {}, mono: {} }, fontSizes: { sm: 13 } }) }));
vi.mock('../theme/code', () => ({ code: () => ({}) }));
vi.mock('./detailTitle', () => ({ detailTitleStyle: () => ({}) }));
const toast = vi.fn();
vi.mock('./Toast', () => ({ useToast: () => toast }));
vi.mock('./MorphIcon', () => ({ MorphIcon: ({ name }) => React.createElement('span', { 'data-icon': name }) }));
const copyText = vi.fn(async () => true);
vi.mock('../lib/clipboard', () => ({ copyText: (...a) => copyText(...a) }));

const { DetailHead, COPIED_MS } = await import('./DetailHead');

describe('DetailHead id copy', () => {
  it('morphs the copy glyph into a check, then back', async () => {
    vi.useFakeTimers();
    render(<DetailHead title="nightly" id="job-42" />);
    const button = screen.getByLabelText('Copy job-42');
    expect(button.querySelector('[data-icon]').getAttribute('data-icon')).toBe('copy');
    await act(async () => { fireEvent.click(button); });
    expect(copyText).toHaveBeenCalledWith('job-42');
    expect(toast).toHaveBeenCalledWith({ title: 'Copied', kind: 'success' });
    expect(button.querySelector('[data-icon]').getAttribute('data-icon')).toBe('check');
    act(() => { vi.advanceTimersByTime(COPIED_MS); });
    expect(button.querySelector('[data-icon]').getAttribute('data-icon')).toBe('copy');
  });

  it('stays on copy when the clipboard refuses', async () => {
    copyText.mockResolvedValueOnce(false);
    render(<DetailHead title="nightly" id="job-42" />);
    const button = screen.getByLabelText('Copy job-42');
    await act(async () => { fireEvent.click(button); });
    expect(button.querySelector('[data-icon]').getAttribute('data-icon')).toBe('copy');
  });
});
