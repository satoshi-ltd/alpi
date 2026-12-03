import { useCallback } from 'react';

import { useToastSubjects } from '../components/ToastSubjects';

const same = (a, b) => String(a ?? '').toLowerCase() === String(b ?? '').toLowerCase();

export function toastSubjectFrom(items, subject) {
  const owner = subject.kind === 'workgroup' ? subject.hub : subject.name;
  const profile = (items ?? []).find((it) => it.kind === 'profile' && (same(it.id, owner) || same(it.name, owner)));
  if (!profile) return null;
  return { shape: subject.kind === 'workgroup' ? null : profile.shape, accent: profile.accent ?? null };
}

export function useRosterToastSubjects(items) {
  const resolve = useCallback((subject) => toastSubjectFrom(items, subject), [items]);
  useToastSubjects(resolve);
}
