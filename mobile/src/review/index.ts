// Y-04-T25: the store's own rating prompt (expo-store-review: SKStoreReviewController / Play
// In-App Review) after a positive moment — the 3rd successful capture, an approval — at most once
// every 90 days, never in the first session after install. Feature code only reports moments:
//
//   import { recordPositiveMoment } from "@/review";
//   onSuccess: () => void recordPositiveMoment("capture");   // capture agent (Y-02 Capture)
//   onSuccess: () => void recordPositiveMoment("approval");  // approvals
//
// The OS decides whether the dialog shows (Apple: ≤ 3 times a year); the app never asks for
// stars itself or links to a review page here. State (counts, last prompt, sessions) is kept on the
// phone only, in plain MMKV `numo9.review` — nothing personal, and kept across sign-outs (the
// rule is per installation, like the OS's own limit). "Contact support" in Settings is the other
// way to give feedback.
import * as StoreReview from "expo-store-review";

import { deviceStore, type KeyValueStore } from "@/config";

export type PositiveMoment = "capture" | "approval";

export const REVIEW_STORE_ID = "numo9.review";
export const REVIEW_INTERVAL_DAYS = 90;
export const CAPTURES_BEFORE_PROMPT = 3;
const DAY_MS = 24 * 60 * 60 * 1000;

const KEYS = {
  sessions: "sessions",
  captures: "captures",
  lastPromptAt: "last-prompt-at",
} as const;

export interface ReviewDeps {
  store?: KeyValueStore;
  now?: () => number;
  review?: Pick<typeof StoreReview, "isAvailableAsync" | "hasAction" | "requestReview">;
}

export type ReviewOutcome =
  "prompted" | "firstSession" | "notYet" | "throttled" | "unavailable" | "failed";

function store(deps: ReviewDeps): KeyValueStore {
  return deps.store ?? deviceStore(REVIEW_STORE_ID);
}

function getNumber(s: KeyValueStore, key: string): number | undefined {
  const raw = s.getString(key);
  const value = raw === undefined ? NaN : Number(raw);
  return Number.isFinite(value) ? value : undefined;
}

function setNumber(s: KeyValueStore, key: string, value: number): void {
  s.set(key, String(value));
}

const counted = new WeakSet<KeyValueStore>();

/**
 * Count this app launch as a session (once per process; AppProviders calls it at start). The
 * first session after install never prompts.
 */
export function beginReviewSession(deps: ReviewDeps = {}): number {
  const s = store(deps);
  const sessions = getNumber(s, KEYS.sessions) ?? 0;
  if (counted.has(s)) return sessions;
  counted.add(s);
  setNumber(s, KEYS.sessions, sessions + 1);
  return sessions + 1;
}

/** Days left before the next prompt may show (0: allowed). */
export function daysUntilNextPrompt(deps: ReviewDeps = {}): number {
  const last = getNumber(store(deps), KEYS.lastPromptAt);
  if (last === undefined) return 0;
  const now = (deps.now ?? Date.now)();
  return Math.max(0, Math.ceil((last + REVIEW_INTERVAL_DAYS * DAY_MS - now) / DAY_MS));
}

/**
 * Report a positive moment; asks the OS for its review prompt when every rule allows it
 * (3rd capture or more / an approval, not the first session, ≥ 90 days since the last prompt).
 */
export async function recordPositiveMoment(
  moment: PositiveMoment,
  deps: ReviewDeps = {},
): Promise<ReviewOutcome> {
  const s = store(deps);
  const sessions = beginReviewSession(deps);
  let captures = getNumber(s, KEYS.captures) ?? 0;
  if (moment === "capture") {
    captures += 1;
    setNumber(s, KEYS.captures, captures);
  }
  if (sessions <= 1) return "firstSession";
  if (moment === "capture" && captures < CAPTURES_BEFORE_PROMPT) return "notYet";
  if (daysUntilNextPrompt(deps) > 0) return "throttled";
  const review = deps.review ?? StoreReview;
  try {
    if (!(await review.isAvailableAsync()) || !(await review.hasAction())) return "unavailable";
    // Recorded before asking: a dialog the OS chose not to show still counts (no retry loop).
    setNumber(s, KEYS.lastPromptAt, (deps.now ?? Date.now)());
    await review.requestReview();
    return "prompted";
  } catch {
    return "failed";
  }
}
