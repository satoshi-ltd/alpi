import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render } from '@testing-library/react';

vi.mock('react-native', () => ({
  View: ({ children, style, testID, accessibilityLabel, onLayout }) => {
    React.useEffect(() => { onLayout?.({ nativeEvent: { layout: { width: 200 } } }); }, []);
    return React.createElement('div', { 'data-testid': testID, 'aria-label': accessibilityLabel, 'data-style': JSON.stringify(style) }, children);
  },
  Text: ({ children }) => React.createElement('span', null, children),
}));
vi.mock('../../theme/ThemeContext', () => ({ useTheme: () => ({ colors: { ink: '#111', ink3: '#999' }, fonts: { sans: { regular: 'G' } }, fontSizes: { xs: 12 } }) }));
const reduce = { on: false };
vi.mock('../../lib/reduceMotion', () => ({ useReduceMotion: () => reduce.on }));

const { DictationWave } = await import('./DictationWave');
const { SLOW_MS } = await import('../../lib/dictation');

afterEach(() => {
  cleanup();
  reduce.on = false;
  vi.useRealTimers();
});

describe('DictationWave (phone)', () => {
  it('keeps the recorded bars while transcribing, dims them under a moving band, and says so after five seconds', () => {
    vi.useFakeTimers();
    const rec = { getStatus: () => ({ durationMillis: 42000, metering: -10 }) };
    const { container, rerender } = render(<DictationWave recorder={rec} state="listening" />);
    act(() => { vi.advanceTimersByTime(300); });
    rerender(<DictationWave recorder={rec} state="transcribing" />);
    expect(container.querySelector('[data-testid="dictation-sweep"]')).not.toBeNull();
    expect(container.textContent).not.toMatch(/Still transcribing/);
    act(() => { vi.advanceTimersByTime(SLOW_MS); });
    expect(container.textContent).toMatch(/Still transcribing · 0:42 of audio/);
  });

  it('holds the bars still, with no band, under reduce motion', () => {
    reduce.on = true;
    const { container } = render(<DictationWave recorder={{ getStatus: () => ({}) }} state="transcribing" />);
    expect(container.querySelector('[data-testid="dictation-sweep"]')).toBeNull();
  });
});
