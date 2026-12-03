// Foreground-only toast for schedule events. Background-killed case is out of scope (would need APNs/FCM relay).

import { useToast } from '../components/Toast';
import { useEventEffect } from './useEvents';
import { STALE_SCHEDULE_TOAST_MS, buildScheduleToast } from '../lib/scheduleToast';

export function useScheduleToast() {
  const toast = useToast();
  useEventEffect(['schedule.failed'], (ev) => {
    if (typeof ev.receivedAt === 'number' && Date.now() - ev.receivedAt > STALE_SCHEDULE_TOAST_MS) return;
    const payload = buildScheduleToast(ev.event, ev.data);
    if (payload) toast(payload);
  });
}
