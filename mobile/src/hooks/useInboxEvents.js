import { useRef } from 'react';

import { STREAM_CONNECTED } from '../lib/streamEvents';
import { useDebouncedCallback } from './useDebouncedCallback';
import { useEventEffect } from './useEvents';

export const INBOX_EVENTS = [
  'session_changed',
  'wg.post',
  'wg.done',
  'wg.blocked',
  STREAM_CONNECTED,
  'schedule.done',
  'schedule.failed',
  'workgroup_changed',
  'workgroup_members',
  'profile_changed',
  'peers_changed',
];

export const INBOX_READ_RANK = { never: 0, visit: 1, stale: 2, always: 3 };
export const INBOX_VISIT = { profiles: 'visit', workgroups: 'visit' };
const NOTHING_DUE = { profiles: 'never', workgroups: 'never' };

export function inboxScopeFor(event) {
  if (event === STREAM_CONNECTED) return { profiles: 'stale', workgroups: 'stale' };
  if (event === 'session_changed') return { profiles: 'always', workgroups: 'never' };
  return { profiles: 'always', workgroups: 'always' };
}

function wider(a, b) {
  return INBOX_READ_RANK[a] >= INBOX_READ_RANK[b] ? a : b;
}

export function mergeInboxScope(a, b) {
  return { profiles: wider(a.profiles, b.profiles), workgroups: wider(a.workgroups, b.workgroups) };
}

export function useInboxEvents(read, events = INBOX_EVENTS) {
  const dueRef = useRef(NOTHING_DUE);
  const readDue = useDebouncedCallback(() => {
    const due = dueRef.current;
    dueRef.current = NOTHING_DUE;
    read?.(due);
  }, 800);
  useEventEffect(events, (ev) => {
    dueRef.current = mergeInboxScope(dueRef.current, inboxScopeFor(ev?.event));
    readDue();
  });
}
