import { beforeEach, describe, expect, it, vi } from 'vitest';

const h = vi.hoisted(() => ({ fail: false }));

vi.mock('expo-local-authentication', () => ({}));
vi.mock('expo-secure-store', () => ({
  setItemAsync: vi.fn(async () => { if (h.fail) throw new Error('keychain'); }),
  deleteItemAsync: vi.fn(async () => {}),
  getItemAsync: vi.fn(async () => null),
}));

import { setBiometricPref } from './biometric';
import { getLockState, setLockState } from './lockState';

beforeEach(() => {
  h.fail = false;
  setLockState({ enabled: false, locked: false, covered: false });
});

describe('setBiometricPref', () => {
  it('turns the live lock on at once', async () => {
    await setBiometricPref(true);
    expect(getLockState().enabled).toBe(true);
  });

  it('turning it off clears a lock in progress', async () => {
    setLockState({ enabled: true, locked: true, covered: true });
    await setBiometricPref(false);
    expect(getLockState()).toMatchObject({ enabled: false, locked: false, covered: false });
  });

  it('leaves the lock off when the setting could not be saved', async () => {
    h.fail = true;
    await setBiometricPref(true);
    expect(getLockState().enabled).toBe(false);
  });
});
