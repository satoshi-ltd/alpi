import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render, screen } from '@testing-library/react';

const h = vi.hoisted(() => ({ toast: vi.fn(), selection: vi.fn() }));
vi.mock('../components/Toast', () => ({ useToast: () => h.toast }));
vi.mock('../lib/haptics', () => ({ selection: h.selection }));

import { usePullRefresh } from './usePullRefresh';

afterEach(cleanup);

function Probe({ refresh }) {
  const { refreshing, onRefresh } = usePullRefresh(refresh);
  return React.createElement('button', { type: 'button', onClick: onRefresh, 'data-refreshing': String(refreshing) }, 'pull');
}

describe('usePullRefresh', () => {
  it('shows the spinner while the refresh runs and hides it after, even when it fails', async () => {
    let release;
    const refresh = vi.fn(() => new Promise((resolve) => { release = resolve; }));
    render(<Probe refresh={refresh} />);
    const btn = screen.getByText('pull');
    await act(async () => { btn.click(); });
    expect(btn.getAttribute('data-refreshing')).toBe('true');
    await act(async () => { release(); });
    expect(btn.getAttribute('data-refreshing')).toBe('false');

    const failing = vi.fn(async () => { throw new Error('offline'); });
    cleanup();
    render(<Probe refresh={failing} />);
    await act(async () => { screen.getByText('pull').click(); });
    expect(screen.getByText('pull').getAttribute('data-refreshing')).toBe('false');
  });

  it('tells the reader when a pull fails instead of hiding the spinner in silence', async () => {
    h.toast.mockClear();
    const failing = vi.fn(async () => { throw new Error('offline'); });
    render(<Probe refresh={failing} />);
    await act(async () => { screen.getByText('pull').click(); });
    expect(h.toast).toHaveBeenCalledWith(expect.objectContaining({ title: 'Couldn’t refresh', hint: 'offline', kind: 'danger' }));
  });
});

describe('usePullRefresh feel', () => {
  it('leaves the haptic to the pull control, so a pull ticks once', async () => {
    h.selection.mockClear();
    render(<Probe refresh={async () => {}} />);
    await act(async () => { screen.getByText('pull').click(); });
    expect(h.selection).not.toHaveBeenCalled();
  });
});
