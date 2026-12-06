import { vi } from "vitest";

import { connectScriptLoaded } from "./onboarding";

/** P-01-T14 — Stripe's Connect script: loaded → resolves; blocked or too slow → rejects (the
 * screen then offers the hosted onboarding page). */
afterEach(() => {
  vi.useRealTimers();
  delete (window as unknown as Record<string, unknown>).StripeConnect;
  document.querySelectorAll("script").forEach((s) => s.remove());
});

it("resolves once window.StripeConnect exists", async () => {
  vi.useFakeTimers();
  const done = connectScriptLoaded(2_000);
  (window as unknown as Record<string, unknown>).StripeConnect = { init: () => undefined };
  await vi.advanceTimersByTimeAsync(300);
  await expect(done).resolves.toBeUndefined();
});

it("rejects when the script fails or times out", async () => {
  const script = document.createElement("script");
  script.src = "https://connect-js.stripe.com/v1.0/connect.js";
  document.head.append(script);
  const failed = connectScriptLoaded(10_000);
  script.dispatchEvent(new Event("error"));
  await expect(failed).rejects.toThrow("failed");
  vi.useFakeTimers();
  const slow = connectScriptLoaded(1_000);
  const check = expect(slow).rejects.toThrow("timed out");
  await vi.advanceTimersByTimeAsync(1_500);
  await check;
});
