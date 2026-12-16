// Y-01-T23: exponential backoff with jitter for the send queue.

export interface BackoffOptions {
  /** Delay before the 2nd attempt (default 2 s). */
  baseMs?: number;
  /** Longest delay (default 5 min). */
  maxMs?: number;
  /** Random number in [0, 1) (Math.random). */
  random?: () => number;
}

/**
 * Delay after `attempts` failed attempts: base × 2^(attempts−1), capped at max, then "equal
 * jitter" — a random value between half and all of it, so phones that lost the connection at the
 * same time do not retry in lockstep.
 */
export function backoffDelay(
  attempts: number,
  { baseMs = 2_000, maxMs = 300_000, random = Math.random }: BackoffOptions = {},
): number {
  const exponential = Math.min(maxMs, baseMs * 2 ** Math.max(0, attempts - 1));
  return Math.round(exponential / 2 + random() * (exponential / 2));
}
