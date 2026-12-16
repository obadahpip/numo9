// Y-01-T19: when the app asks to be unlocked again (UX §3.1 #11: biometric re-auth after 5 min in
// the background, configurable 1 / 5 / 15 min).

export const LOCK_TIMEOUT_OPTIONS = [1, 5, 15] as const;
export type LockTimeoutMinutes = (typeof LOCK_TIMEOUT_OPTIONS)[number];
export const DEFAULT_LOCK_TIMEOUT: LockTimeoutMinutes = 5;

export function isLockTimeout(value: unknown): value is LockTimeoutMinutes {
  return LOCK_TIMEOUT_OPTIONS.includes(value as LockTimeoutMinutes);
}

/** A stored setting, or the default when absent or not one of the options. */
export function parseLockTimeout(value: string | null): LockTimeoutMinutes {
  const n = value === null ? NaN : Number(value);
  return isLockTimeout(n) ? n : DEFAULT_LOCK_TIMEOUT;
}

export interface LockCheck {
  /** When the app went to the background (ms), null when it never did. */
  backgroundedAt: number | null;
  /** Now (ms), when it comes back. */
  now: number;
  timeoutMinutes: LockTimeoutMinutes;
  /** The app lock is on (biometric unlock enabled on this phone). */
  appLockEnabled: boolean;
}

/**
 * Lock when the app lock is on and the app stayed in the background at least the timeout. A
 * clock that went backwards (time zone or manual change while away) locks too: the elapsed time
 * is unknown, so the safe answer wins.
 */
export function shouldLock({ backgroundedAt, now, timeoutMinutes, appLockEnabled }: LockCheck) {
  if (!appLockEnabled || backgroundedAt === null) return false;
  const away = now - backgroundedAt;
  return away < 0 || away >= timeoutMinutes * 60_000;
}
