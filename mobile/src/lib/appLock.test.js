import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('./biometric', () => ({
  authenticate: vi.fn(async () => false),
  biometricCapabilities: vi.fn(async () => ({ hasHardware: true, enrolled: true, label: 'Face ID' })),
  getBiometricPref: vi.fn(async () => false),
}));

import { LOCK_AFTER_MS, RECENT_PASS_MS, _resetUnlockForTests, lockOnReturn, unlockForAction, unlockOnce } from './appLock';
import { getLockState, setLockState } from './lockState';

beforeEach(() => {
  _resetUnlockForTests();
  setLockState({ enabled: false, locked: false, covered: false });
});

describe('unlockForAction', () => {
  it('does not ask twice when the lock screen was just passed, and asks again later', async () => {
    let clock = 1000;
    const now = () => clock;
    const auth = vi.fn(async () => true);
    await unlockOnce('Face ID', { auth, now });
    clock += RECENT_PASS_MS - 1;
    expect(await unlockForAction({ enabled: async () => ({ label: 'Face ID' }), auth, now })).toBe(true);
    expect(auth).toHaveBeenCalledTimes(1);
    clock += 2;
    await unlockForAction({ enabled: async () => ({ label: 'Face ID' }), auth, now });
    expect(auth).toHaveBeenCalledTimes(2);
  });

  it('passes without a prompt when the lock is off', async () => {
    const auth = vi.fn();
    expect(await unlockForAction({ enabled: async () => null, auth })).toBe(true);
    expect(auth).not.toHaveBeenCalled();
  });

  it('shares one prompt between the lock screen and a notification action, and a pass unlocks the app', async () => {
    setLockState({ locked: true });
    let pass;
    const auth = vi.fn(() => new Promise((resolve) => { pass = resolve; }));
    const fromLock = unlockOnce('Face ID', { auth });
    const fromAction = unlockForAction({ enabled: async () => ({ label: 'Face ID' }), auth });
    await Promise.resolve();
    await Promise.resolve();
    pass(true);
    expect(await fromLock).toBe(true);
    expect(await fromAction).toBe(true);
    expect(auth).toHaveBeenCalledTimes(1);
    expect(getLockState().locked).toBe(false);
  });

  it('asks for the biometric and returns its answer when the lock is on', async () => {
    const auth = vi.fn(async () => false);
    expect(await unlockForAction({ enabled: async () => ({ label: 'Face ID' }), auth })).toBe(false);
    expect(auth).toHaveBeenCalledTimes(1);
  });
});

describe('lockOnReturn', () => {
  it('locks only after five minutes away', () => {
    expect(lockOnReturn(0, LOCK_AFTER_MS - 1)).toBe(false);
    expect(lockOnReturn(0, LOCK_AFTER_MS)).toBe(true);
    expect(lockOnReturn(null, LOCK_AFTER_MS * 10)).toBe(false);
  });
});
