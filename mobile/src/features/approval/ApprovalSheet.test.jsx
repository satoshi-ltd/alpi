import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';

afterEach(cleanup);

const h = vi.hoisted(() => ({ respond: vi.fn(), later: vi.fn(), warning: vi.fn(), success: vi.fn(), toast: vi.fn(), canAdmin: true, busy: false, current: null, options: null }));

const guard = vi.hoisted(() => ({ on: false }));
vi.mock('../../../../common/approval.mjs', async (load) => {
  const real = await load();
  return { ...real, justShown: (...args) => guard.on && real.justShown(...args) };
});
vi.mock('../../lib/haptics', () => ({ warning: h.warning, success: h.success }));

vi.mock('react-native', () => {
  const View = ({ children, style, ...p }) => React.createElement('div', p, children);
  const Text = ({ children, style, ...p }) => React.createElement('span', p, children);
  const Pressable = ({ children, onPress, disabled, hitSlop, style, ...p }) =>
    React.createElement(
      'button',
      { type: 'button', onClick: onPress, disabled },
      typeof children === 'function' ? children({ pressed: false }) : children,
    );
  const ScrollView = ({ children }) => React.createElement('div', {}, children);
  return { View, Text, Pressable, ScrollView, StyleSheet: { create: (x) => x } };
});

vi.mock('../../hooks/useDaemonData', () => ({ useProfileSummaries: () => ({ data: { profiles: [{ name: 'doc', shape: 'heart', accent: '#f36a8a' }] } }) }));
vi.mock('../../components/Fold', () => ({ Fold: ({ shape, color, state }) => React.createElement('span', { 'data-shape': shape ?? 'none', 'data-color': color ?? '', 'data-state': state ?? '' }) }));
vi.mock('../../components/Button', () => ({ Button: ({ title, onPress, disabled, variant }) => React.createElement('button', { type: 'button', onClick: onPress, disabled, 'data-variant': variant }, React.createElement('span', {}, title)) }));
vi.mock('../../components/Toast', () => ({ useToast: () => h.toast }));
vi.mock('../../hooks/useActiveRole', () => ({ useCanAdminEarly: () => h.canAdmin }));
vi.mock('../../lib/appActive', () => ({ useScreenInterval: () => {} }));
vi.mock('../../components/Sheet', () => ({
  Sheet: ({ open, children, onClose, dismissible }) => (open ? React.createElement('div', { 'data-sheet': 'true', 'data-dismissible': String(dismissible ?? true) }, React.createElement('button', { type: 'button', onClick: onClose }, 'close'), children) : null),
}));
vi.mock('../../theme/ThemeContext', async () => {
  const tokens = await import('../../theme/tokens');
  return {
    useTheme: () => ({
      colors: { ink: '#000', ink2: '#333', ink3: '#666', ink4: '#999', bgPane: '#fff', field: '#fafafa', line2: '#eee', hover: '#f4f4f4', danger: '#f00', warning: '#fc0' },
      fonts: { sans: { regular: 'r', medium: 'm', semibold: 's', bold: 'b' }, mono: 'mono' },
      fontSizes: tokens.fontSizes,
    }),
  };
});
vi.mock('./useApprovalQueue', () => ({
  useApprovalQueue: (options) => {
    h.options = options;
    return { current: h.current, busy: h.busy, error: null, respond: h.respond, later: h.later };
  },
}));

import { act } from 'react';
import { ApprovalSheet } from './ApprovalSheet';

const LIVE = { request_id: 'a1', command: 'rm -rf build', pattern: 'recursive rm', severity: 'caution', profile: 'doc', cwd: '/git/alf', grants: ['session', 'always'] };
const PARKED = { ...LIVE, request_id: 'p1', grants: ['always'], parked: true, job_title: 'Nightly backup', askedAt: new Date(2026, 11, 23, 9, 40).getTime(), deadline: new Date(2026, 11, 24, 9, 40).getTime() };
const press = (label) => fireEvent.click(screen.getByText(label).closest('button'));

beforeEach(() => {
  h.current = LIVE;
  h.canAdmin = true;
  h.busy = false;
  h.respond.mockReset().mockResolvedValue(true);
  h.later.mockReset();
  h.toast.mockReset();
  h.warning.mockClear();
  h.success.mockClear();
  vi.useFakeTimers({ toFake: ['Date'], now: new Date(2026, 11, 23, 12, 0) });
});
afterEach(() => vi.useRealTimers());

describe("ApprovalSheet asker's mark", () => {
  const state = (c) => c.querySelector('[data-shape]').getAttribute('data-state');

  it('waits in needs', () => {
    const { container } = render(<ApprovalSheet />);
    expect(state(container)).toBe('needs');
  });

  it('turns done with the success haptic on an allow, and keeps done once the reply lands', async () => {
    h.respond.mockReset().mockResolvedValue(true);
    h.success.mockClear();
    const { container } = render(<ApprovalSheet />);
    await act(async () => fireEvent.click(screen.getByText('Allow once').closest('button')));
    expect(state(container)).toBe('done');
    expect(h.success).toHaveBeenCalledTimes(1);
    expect(h.respond).toHaveBeenCalledWith('once');
  });

  it('rests idle after Deny without the success haptic', async () => {
    h.respond.mockReset().mockResolvedValue(true);
    h.success.mockClear();
    const { container } = render(<ApprovalSheet />);
    await act(async () => fireEvent.click(screen.getByText('Deny').closest('button')));
    expect(state(container)).toBe('idle');
    expect(h.success).not.toHaveBeenCalled();
  });

  it('goes back to needs when the reply fails', async () => {
    h.respond.mockReset().mockResolvedValue(false);
    const { container } = render(<ApprovalSheet />);
    await act(async () => fireEvent.click(screen.getByText('Allow once').closest('button')));
    expect(state(container)).toBe('needs');
  });
});

describe('ApprovalSheet request', () => {
  it('names who asks, what for and why, without a danger sign', () => {
    const { container } = render(<ApprovalSheet />);
    const mark = container.querySelector('[data-shape]');
    expect(mark.getAttribute('data-shape')).toBe('heart');
    expect(mark.getAttribute('data-color')).toBe('#f36a8a');
    expect(screen.getByText('doc')).toBeTruthy();
    expect(screen.getByText('wants to run a command')).toBeTruthy();
    expect(screen.getByText('alpi asks before any recursive rm.')).toBeTruthy();
    expect(container.querySelector('[data-icon]')).toBeNull();
  });

  it('says how long is left before it is denied', () => {
    h.current = { ...LIVE, deadline: Date.now() + 42_000 };
    render(<ApprovalSheet />);
    expect(screen.getByText('denied in 42 s')).toBeTruthy();
  });

  it('puts Deny and Allow once side by side as equals', () => {
    render(<ApprovalSheet />);
    expect(screen.getByText('Deny').closest('button').getAttribute('data-variant')).toBe('secondary');
    expect(screen.getByText('Allow once').closest('button').getAttribute('data-variant')).toBe('primary');
  });
});

describe('ApprovalSheet standing answers', () => {
  it('says what each one covers and until when, and answers with its value', () => {
    render(<ApprovalSheet />);
    expect(screen.getByText('Stop asking for any recursive rm in doc')).toBeTruthy();
    expect(screen.getByText('then it asks again')).toBeTruthy();
    expect(screen.getByText('you can take it back in doc’s settings')).toBeTruthy();
    press('Until alpi restarts');
    expect(h.respond).toHaveBeenCalledWith('session');
  });

  it('saves the answer from now on', () => {
    render(<ApprovalSheet />);
    press('From now on');
    expect(h.respond).toHaveBeenCalledWith('always');
  });

  it('sends a member to an admin to take it back', () => {
    h.canAdmin = false;
    render(<ApprovalSheet />);
    expect(screen.getByText('an admin can take it back in doc’s settings')).toBeTruthy();
  });

  it('offers none for a command that has to be asked every time', () => {
    h.current = { ...LIVE, grants: [] };
    render(<ApprovalSheet />);
    expect(screen.queryByText(/Stop asking/)).toBeNull();
    expect(screen.queryByText('From now on')).toBeNull();
  });

  it('offers only the saved answer on a daemon that does not say which ones it takes', () => {
    h.current = { ...LIVE, grants: null };
    render(<ApprovalSheet />);
    expect(screen.queryByText('Until alpi restarts')).toBeNull();
    expect(screen.getByText('it is saved in config.yaml')).toBeTruthy();
  });
});

describe('ApprovalSheet for a paused job', () => {
  beforeEach(() => { h.current = PARKED; });

  it('says which job waits, since when and until when, and what an answer starts', () => {
    render(<ApprovalSheet />);
    expect(screen.getByText('paused in Nightly backup')).toBeTruthy();
    expect(screen.getByText('since 09:40')).toBeTruthy();
    expect(screen.getByText('It waits until tomorrow 09:40. Your answer starts one more run of Nightly backup.')).toBeTruthy();
    expect(screen.queryByText(/denied in/)).toBeNull();
  });

  it('answers nothing when it is closed or left for later', () => {
    const { container } = render(<ApprovalSheet />);
    expect(container.querySelector('[data-sheet]').getAttribute('data-dismissible')).toBe('true');
    fireEvent.click(screen.getByText('close'));
    press('Decide later');
    expect(h.later).toHaveBeenCalledTimes(2);
    expect(h.respond).not.toHaveBeenCalled();
  });

  it('reads the clock when it opens, not when the app started', () => {
    h.current = null;
    const { rerender } = render(<ApprovalSheet />);
    vi.setSystemTime(new Date(2026, 11, 24, 8, 0));
    h.current = { ...PARKED };
    rerender(<ApprovalSheet />);
    expect(screen.getByText(/^It waits until 09:40\./)).toBeTruthy();
  });

  it('cannot be left while its answer is on the way, so a failure is still seen', () => {
    h.busy = true;
    const { container } = render(<ApprovalSheet />);
    expect(container.querySelector('[data-sheet]').getAttribute('data-dismissible')).toBe('false');
    fireEvent.click(screen.getByText('close'));
    expect(h.later).not.toHaveBeenCalled();
  });

  it.each([
    ['in its place', () => {}],
    ['a moment after it left', (view) => { h.current = null; view.rerender(<ApprovalSheet />); }],
  ])('takes no answer at first when a live request appears %s', (_name, leave) => {
    guard.on = true;
    try {
      const view = render(<ApprovalSheet />);
      vi.setSystemTime(Date.now() + 5_000);
      leave(view);
      h.current = { ...LIVE };
      view.rerender(<ApprovalSheet />);
      press('Allow once');
      fireEvent.click(screen.getByText('close'));
      expect(h.respond).not.toHaveBeenCalled();
      expect(h.success).not.toHaveBeenCalled();
      vi.setSystemTime(Date.now() + 700);
      press('Allow once');
      expect(h.respond).toHaveBeenCalledWith('once');
    } finally {
      guard.on = false;
    }
  });

  it('runs the job again on an allow', () => {
    render(<ApprovalSheet />);
    press('Allow and run');
    expect(h.respond).toHaveBeenCalledWith('once');
  });

  it('does not buzz, because the owner opened it', () => {
    render(<ApprovalSheet />);
    expect(h.warning).not.toHaveBeenCalled();
  });
});

describe('ApprovalSheet dismissal contract', () => {
  it('words no Cancel — the sheet close icon owns dismissal', () => {
    render(<ApprovalSheet />);
    expect(screen.queryByText('Cancel')).toBeNull();
  });

  it('keeps Deny as a worded action because it is a decision, not a dismissal', () => {
    h.respond.mockClear();
    render(<ApprovalSheet />);
    fireEvent.click(screen.getByText('Deny').closest('button'));
    expect(h.respond).toHaveBeenCalledWith('deny');
  });

  it('denies a live request when it is closed', () => {
    render(<ApprovalSheet />);
    fireEvent.click(screen.getByText('close'));
    expect(h.respond).toHaveBeenCalledWith('deny');
    expect(h.later).not.toHaveBeenCalled();
  });

  it('says so when the answer came too late', () => {
    render(<ApprovalSheet />);
    h.options.onRejected('unknown or already resolved', LIVE);
    expect(h.toast).toHaveBeenCalledWith(expect.objectContaining({ title: 'That answer came too late', hint: expect.stringContaining('already resolved'), subject: 'doc' }));
  });

  it('cannot be swiped or tapped away: a stray gesture is not a denial', () => {
    const { container } = render(<ApprovalSheet />);
    expect(container.querySelector('[data-sheet]').getAttribute('data-dismissible')).toBe('false');
  });
});

describe('ApprovalSheet feel', () => {
  it('buzzes a warning once when a request opens the sheet, not on every render', () => {
    h.warning.mockClear();
    const { rerender } = render(<ApprovalSheet />);
    rerender(<ApprovalSheet />);
    expect(h.warning).toHaveBeenCalledTimes(1);
  });
});
