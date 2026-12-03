import { describe, expect, it, vi } from 'vitest';
import { renderHook } from '@testing-library/react';

const h = vi.hoisted(() => ({ fn: null, toast: null }));
vi.mock('./useEvents', () => ({ useEventEffect: (_kinds, fn) => { h.fn = fn; } }));
vi.mock('../components/Toast', () => ({ useToast: () => h.toast }));
vi.mock('../lib/scheduleToast', () => ({ STALE_SCHEDULE_TOAST_MS: 15000, buildScheduleToast: (event, data) => ({ title: event, hint: data.job_id }) }));

import { useScheduleToast } from './useScheduleToast';

describe('useScheduleToast', () => {
  it('toasts a failure as it happens and stays quiet for one replayed after an absence', () => {
    h.toast = vi.fn();
    renderHook(() => useScheduleToast());
    h.fn({ event: 'schedule.failed', data: { job_id: 'now' }, at: Date.now() / 1000 - 600, receivedAt: Date.now() });
    h.fn({ event: 'schedule.failed', data: { job_id: 'old' }, at: Date.now() / 1000, receivedAt: Date.now() - 600000 });
    expect(h.toast).toHaveBeenCalledTimes(1);
    expect(h.toast).toHaveBeenCalledWith({ title: 'schedule.failed', hint: 'now' });
  });
});
