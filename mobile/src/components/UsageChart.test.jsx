import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';

const h = vi.hoisted(() => ({ mode: undefined }));

afterEach(() => {
  cleanup();
  h.mode = undefined;
  delete globalThis.__tilesW;
});

vi.mock('react-native', () => {
  const View = ({ children, style, accessibilityLabel, onLayout, ...p }) => {
    React.useEffect(() => {
      if (onLayout) onLayout({ nativeEvent: { layout: { width: globalThis.__tilesW ?? 0 } } });
    }, []);
    return React.createElement('div', { ...p, 'data-style': JSON.stringify(Object.assign({}, ...[style].flat(Infinity).filter(Boolean))), ...(accessibilityLabel ? { 'aria-label': accessibilityLabel } : {}) }, children);
  };
  const Text = ({ children, style, numberOfLines, ...p }) => React.createElement('span', p, children);
  const Pressable = ({ children, onPress, style, accessibilityLabel, ...p }) =>
    React.createElement('button', { type: 'button', onClick: onPress, 'aria-label': accessibilityLabel, ...p }, children);
  return { View, Text, Pressable };
});

vi.mock('../theme/ThemeContext', async () => {
  const tokens = await import('../theme/tokens');
  return {
    useTheme: () => ({
      mode: h.mode,
      colors: {
        bgPane: '#ffffff', line2: '#ddd', accent: '#8a5a0a',
        ink: '#000', ink2: '#333', ink3: '#666', ink4: '#999',
      },
      fonts: {
        sans: { regular: 'r', medium: 'm', semibold: 's', bold: 'b' },
        mono: 'mono', monoMedium: 'monoMedium', monoSemibold: 'monoSemibold',
      },
      fontSizes: tokens.fontSizes,
    }),
  };
});

import { mixHex } from '../../../common/color.mjs';
import { accentTint } from '../../../common/tint.mjs';
import { toUsageDays } from '../../../common/usage.mjs';
import { UsageChart } from './UsageChart';

const DAYS = toUsageDays([
  { iso: '2026-09-27', tokIn: 1000, tokOut: 200, cost: 0.5 },
  { iso: '2026-09-28', tokIn: 3000, tokOut: 500, cost: 1.25 },
]);

describe('UsageChart', () => {
  it('renders nothing without days', () => {
    const { container } = render(<UsageChart days={[]} />);
    expect(container.innerHTML).toBe('');
  });

  it('shows today, the token tiles and the 14-day totals', () => {
    render(<UsageChart days={DAYS} />);
    expect(screen.getByText('$1.25')).toBeTruthy();
    expect(screen.getByText('3K')).toBeTruthy();
    expect(screen.getByText('500')).toBeTruthy();
    expect(screen.getByText('Avg / day')).toBeTruthy();
    expect(screen.getByText('14-day total $1.75 · 4K in / 700 out')).toBeTruthy();
  });

  it('collapses the track when the whole range is empty', () => {
    const empty = toUsageDays([
      { iso: '2026-06-27', tokIn: 0, tokOut: 0, cost: 0 },
      { iso: '2026-06-28', tokIn: 0, tokOut: 0, cost: 0 },
      { iso: '2026-06-29', tokIn: 0, tokOut: 0, cost: 0 },
    ]);
    render(<UsageChart days={empty} />);
    expect(screen.getByText('No usage in the last 3 days')).toBeTruthy();
    expect(screen.queryAllByLabelText(/ usage$/).length).toBe(0);
    expect(screen.queryByText(/day total/)).toBeNull();
    expect(screen.getByText('Avg / day')).toBeTruthy();
  });

  it('drops a lingering selection when the range turns empty', () => {
    const { rerender } = render(<UsageChart days={DAYS} />);
    fireEvent.click(screen.getAllByLabelText(/ usage$/)[DAYS.length - 1]);
    expect(screen.getByLabelText('Selected day')).toBeTruthy();
    const empty = toUsageDays([
      { iso: '2026-06-28', tokIn: 0, tokOut: 0, cost: 0 },
      { iso: '2026-06-29', tokIn: 0, tokOut: 0, cost: 0 },
    ]);
    rerender(<UsageChart days={empty} />);
    expect(screen.queryByLabelText('Selected day')).toBeNull();
    expect(screen.getByText('No usage in the last 2 days')).toBeTruthy();
  });

  it('turns the last tile into the daily cap with what is left', () => {
    render(<UsageChart days={DAYS} capLine={5} />);
    expect(screen.getByText('Cap / day')).toBeTruthy();
    expect(screen.getByText('75% left')).toBeTruthy();
  });

  it('prefers the 30-day total when the daemon sends one', () => {
    render(<UsageChart days={DAYS} total30={{ cost: 9, tokIn: 20000, tokOut: 4000 }} />);
    expect(screen.getByText('30-day total $9.00 · 20K in / 4K out')).toBeTruthy();
  });

  it('pins a day on press and releases it on a second press', () => {
    render(<UsageChart days={DAYS} />);
    fireEvent.click(screen.getByLabelText('9/27 usage'));
    expect(screen.getByLabelText('Selected day').textContent).toContain('$0.50');
    expect(screen.getByLabelText('Selected day').textContent).toContain('1K in / 200 out');
    fireEvent.click(screen.getByLabelText('9/27 usage'));
    expect(screen.queryByLabelText('Selected day')).toBeNull();
  });

  it('puts today and the cap on one line and input and output on the next when the tiles are narrow', () => {
    globalThis.__tilesW = 340;
    render(<UsageChart days={DAYS} capLine={5} />);
    expect(screen.getByText('Cap left')).toBeTruthy();
    expect(screen.queryByText('Cap / day')).toBeNull();
    expect(screen.getByText('Input')).toBeTruthy();
    expect(screen.getByText('Output')).toBeTruthy();
    const labels = [...document.querySelectorAll('span')].map((n) => n.textContent);
    expect(labels.indexOf('Today')).toBeLessThan(labels.indexOf('Cap left'));
    expect(labels.indexOf('Cap left')).toBeLessThan(labels.indexOf('Input'));
  });

  it('keeps the four tiles in one row when there is room', () => {
    globalThis.__tilesW = 640;
    render(<UsageChart days={DAYS} capLine={5} />);
    expect(screen.getByText('Cap / day')).toBeTruthy();
    const labels = [...document.querySelectorAll('span')].map((n) => n.textContent);
    expect(labels.indexOf('Input')).toBeLessThan(labels.indexOf('Cap / day'));
  });
});

describe('UsageChart input tint', () => {
  const backgrounds = (container) => [...container.querySelectorAll('[data-style]')].map((n) => JSON.parse(n.getAttribute('data-style')).backgroundColor).filter(Boolean);

  it('draws the input bars from the accent\'s lift in light', () => {
    h.mode = 'light';
    const { container } = render(<UsageChart days={DAYS} accent="#3899e2" />);
    const want = accentTint('#3899e2', '#ffffff', 0.24, 'light');
    expect(want).toMatch(/^#[0-9a-f]{6}$/);
    expect(backgrounds(container)).toContain(want);
    expect(backgrounds(container)).not.toContain(mixHex('#3899e2', 0.24, '#ffffff'));
  });

  it('keeps today\'s mix of the accent in dark', () => {
    h.mode = 'dark';
    const { container } = render(<UsageChart days={DAYS} accent="#3899e2" />);
    expect(backgrounds(container)).toContain(mixHex('#3899e2', 0.24, '#ffffff'));
  });

  it('keeps today\'s mix when the chart takes the app accent, which has no lift', () => {
    h.mode = 'light';
    const { container } = render(<UsageChart days={DAYS} />);
    expect(backgrounds(container)).toContain(mixHex('#8a5a0a', 0.24, '#ffffff'));
  });
});
