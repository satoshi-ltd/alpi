import { authenticate, biometricCapabilities, getBiometricPref } from './biometric';
import { setLockState } from './lockState';

export const LOCK_AFTER_MS = 5 * 60 * 1000;

export function lockOnReturn(awayAt, now) {
  return awayAt != null && now - awayAt >= LOCK_AFTER_MS;
}

export async function lockEnabled({ pref = getBiometricPref, caps = biometricCapabilities } = {}) {
  if (!(await pref())) return null;
  const c = await caps();
  return c.hasHardware && c.enrolled ? c : null;
}

export const RECENT_PASS_MS = 10 * 1000;

let inFlight = null;
let passedAt = null;

export function _resetUnlockForTests() {
  inFlight = null;
  passedAt = null;
}

// One prompt at a time: Android cancels a second concurrent authenticate, and a pass from either caller unlocks the app.
export function unlockOnce(label, { auth = authenticate, now = Date.now } = {}) {
  if (!inFlight) {
    inFlight = Promise.resolve(auth(`Unlock alpi with ${label}`))
      .then((ok) => {
        if (ok) {
          passedAt = now();
          setLockState({ locked: false });
        }
        return ok === true;
      }, () => false)
      .finally(() => { inFlight = null; });
  }
  return inFlight;
}

export async function unlockForAction({ enabled = lockEnabled, auth = authenticate, now = Date.now } = {}) {
  const caps = await enabled();
  if (!caps) return true;
  if (!inFlight && passedAt != null && now() - passedAt < RECENT_PASS_MS) return true;
  return unlockOnce(caps.label, { auth, now });
}
