import { describe, expect, it, vi } from 'vitest';

vi.mock('../components/ToastSubjects', () => ({ useToastSubjects: () => {} }));

import { toastSubjectFrom } from './toastSubjects';

const ROSTER = [
  { kind: 'profile', id: 'doc', name: 'doc', shape: 'crane', accent: '#3899e2' },
  { kind: 'workgroup', id: 'alpha', profile: 'doc' },
];

describe('the profile a toast is about', () => {
  it('draws a profile in its own shape and accent', () => {
    expect(toastSubjectFrom(ROSTER, { kind: 'profile', name: 'DOC' })).toEqual({ shape: 'crane', accent: '#3899e2' });
  });

  it('lights a workgroup in its hub profile’s accent', () => {
    expect(toastSubjectFrom(ROSTER, { kind: 'workgroup', name: 'alpha', hub: 'doc' })).toEqual({ shape: null, accent: '#3899e2' });
  });

  it('knows nothing of a profile off the roster', () => {
    expect(toastSubjectFrom(ROSTER, { kind: 'profile', name: 'abby' })).toBeNull();
    expect(toastSubjectFrom(null, { kind: 'profile', name: 'doc' })).toBeNull();
  });
});
