// Y-04-T25 — the in-app review prompt: "Prompt appears at most once per 90 days" (Jest), never in
// the first session, after the 3rd successful capture or an approval, only when the OS offers it.
import type { KeyValueStore } from "@/config";

import {
  beginReviewSession,
  CAPTURES_BEFORE_PROMPT,
  daysUntilNextPrompt,
  recordPositiveMoment,
  REVIEW_INTERVAL_DAYS,
  type ReviewDeps,
} from "..";

const DAY = 24 * 60 * 60 * 1000;
const START = Date.parse("2026-12-16T12:00:00Z");

function memory(): KeyValueStore {
  const data = new Map<string, string>();
  return { getString: (k) => data.get(k), set: (k, v) => void data.set(k, v) };
}

/** One installation: its store, a clock, the OS review API; `launch()` = a new app session. */
function install() {
  let now = START;
  let store = memory();
  const shared = new Map<string, string>();
  // A new process sees the same data but counts its own session (new store object).
  const relaunch = () => {
    const next: KeyValueStore = {
      getString: (k) => shared.get(k),
      set: (k, v) => void shared.set(k, v),
    };
    store = next;
    beginReviewSession(deps());
  };
  const review = {
    isAvailableAsync: jest.fn(async () => true),
    hasAction: jest.fn(async () => true),
    requestReview: jest.fn(async () => undefined),
  };
  const deps = (): ReviewDeps => ({ store, now: () => now, review });
  relaunch();
  return {
    review,
    deps,
    relaunch,
    advance: (days: number) => {
      now += days * DAY;
    },
    moment: (kind: "capture" | "approval") => recordPositiveMoment(kind, deps()),
  };
}

test("never in the first session, even after many captures and an approval", async () => {
  const app = install();
  for (let i = 0; i < 5; i += 1) expect(await app.moment("capture")).toBe("firstSession");
  expect(await app.moment("approval")).toBe("firstSession");
  expect(app.review.requestReview).not.toHaveBeenCalled();
});

test("the 3rd successful capture prompts (counted across sessions)", async () => {
  const app = install();
  expect(await app.moment("capture")).toBe("firstSession"); // 1st, first session
  app.relaunch();
  expect(await app.moment("capture")).toBe("notYet"); // 2nd
  expect(CAPTURES_BEFORE_PROMPT).toBe(3);
  expect(await app.moment("capture")).toBe("prompted"); // 3rd
  expect(app.review.requestReview).toHaveBeenCalledTimes(1);
});

test("at most once per 90 days, whatever the moments", async () => {
  const app = install();
  app.relaunch();
  expect(await app.moment("approval")).toBe("prompted");
  const outcomes = [];
  for (let i = 0; i < 5; i += 1) outcomes.push(await app.moment("capture"));
  expect(outcomes).toEqual(["notYet", "notYet", "throttled", "throttled", "throttled"]);
  expect(await app.moment("approval")).toBe("throttled");
  expect(app.review.requestReview).toHaveBeenCalledTimes(1);
  expect(daysUntilNextPrompt(app.deps())).toBe(REVIEW_INTERVAL_DAYS);

  app.advance(89);
  app.relaunch();
  expect(await app.moment("approval")).toBe("throttled");
  expect(daysUntilNextPrompt(app.deps())).toBe(1);

  app.advance(1);
  expect(await app.moment("approval")).toBe("prompted");
  expect(app.review.requestReview).toHaveBeenCalledTimes(2);
  // A year of daily approvals: at most 5 prompts (every 90 days).
  for (let day = 0; day < 365; day += 1) {
    app.advance(1);
    await app.moment("approval");
  }
  expect(app.review.requestReview.mock.calls.length).toBeLessThanOrEqual(2 + 5);
  expect(app.review.requestReview.mock.calls.length).toBeGreaterThanOrEqual(2 + 4);
});

test("no prompt when the OS can't show one; nothing recorded then", async () => {
  const app = install();
  app.relaunch();
  app.review.isAvailableAsync.mockResolvedValueOnce(false);
  expect(await app.moment("approval")).toBe("unavailable");
  expect(daysUntilNextPrompt(app.deps())).toBe(0);
  app.review.requestReview.mockRejectedValueOnce(new Error("store"));
  expect(await app.moment("approval")).toBe("failed");
  expect(daysUntilNextPrompt(app.deps())).toBe(REVIEW_INTERVAL_DAYS); // asked once: no retry loop
});

test("a launch is counted once per process", () => {
  const store = memory();
  expect(beginReviewSession({ store })).toBe(1);
  expect(beginReviewSession({ store })).toBe(1);
});
