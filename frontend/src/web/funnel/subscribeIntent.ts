/**
 * "Subscribe now" across the email verification (Q-01-T17): the package and interval chosen on
 * the pricing page are kept in this browser's localStorage for 7 days, so that after the visitor
 * verifies the email and signs in, `/subscribe` can open Stripe Checkout for them. The same choice
 * is also stored with the sign-up's acquisition attribution on the server (Q-01-T16).
 */
export const PENDING_SUBSCRIPTION_KEY = "numo9.pendingSubscription";
const MAX_AGE_MS = 7 * 24 * 60 * 60 * 1000;

export interface PendingSubscription {
  package: string;
  interval: "month" | "year";
}

export function savePendingSubscription(pkg: string, interval: "month" | "year"): void {
  try {
    window.localStorage.setItem(
      PENDING_SUBSCRIPTION_KEY,
      JSON.stringify({ package: pkg, interval, at: Date.now() }),
    );
  } catch {
    // storage disabled: the visitor picks the package again on the subscription page
  }
}

export function readPendingSubscription(now = Date.now()): PendingSubscription | null {
  try {
    const raw = window.localStorage.getItem(PENDING_SUBSCRIPTION_KEY);
    if (!raw) return null;
    const value = JSON.parse(raw) as { package?: unknown; interval?: unknown; at?: unknown };
    if (
      typeof value.package !== "string" ||
      !/^[a-z0-9_-]{1,32}$/.test(value.package) ||
      (value.interval !== "month" && value.interval !== "year") ||
      typeof value.at !== "number" ||
      now - value.at > MAX_AGE_MS
    )
      return null;
    return { package: value.package, interval: value.interval };
  } catch {
    return null;
  }
}

export function clearPendingSubscription(): void {
  try {
    window.localStorage.removeItem(PENDING_SUBSCRIPTION_KEY);
  } catch {
    // nothing to clear
  }
}
