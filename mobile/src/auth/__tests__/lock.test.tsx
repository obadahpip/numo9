// Y-01-T19: background timeout of the app lock (1 / 5 / 15 min, default 5).
import { act, render } from "@testing-library/react-native";
import { AppState, type AppStateStatus } from "react-native";

import { DEFAULT_LOCK_TIMEOUT, LOCK_TIMEOUT_OPTIONS, SessionProvider, shouldLock } from "@/auth";
import { createTestSession } from "@/test/auth";
import { providersWrapper } from "@/test/render";

const MIN = 60_000;
const T0 = Date.UTC(2026, 11, 16, 9);
const BIOMETRIC = JSON.stringify({ marker: "m", level: 3, types: [2] });

describe("shouldLock", () => {
  test("options and default", () => {
    expect(LOCK_TIMEOUT_OPTIONS).toEqual([1, 5, 15]);
    expect(DEFAULT_LOCK_TIMEOUT).toBe(5);
  });

  test.each([1, 5, 15] as const)("%i min: locks at the timeout, not a second before", (timeout) => {
    const base = { backgroundedAt: T0, timeoutMinutes: timeout, appLockEnabled: true };
    expect(shouldLock({ ...base, now: T0 + timeout * MIN - 1000 })).toBe(false);
    expect(shouldLock({ ...base, now: T0 + timeout * MIN })).toBe(true);
    expect(shouldLock({ ...base, now: T0 + 2 * timeout * MIN })).toBe(true);
  });

  test("no app lock, never backgrounded → never locks; clock moved backwards → locks", () => {
    expect(
      shouldLock({
        backgroundedAt: T0,
        now: T0 + 60 * MIN,
        timeoutMinutes: 5,
        appLockEnabled: false,
      }),
    ).toBe(false);
    expect(
      shouldLock({
        backgroundedAt: null,
        now: T0 + 60 * MIN,
        timeoutMinutes: 5,
        appLockEnabled: true,
      }),
    ).toBe(false);
    expect(
      shouldLock({ backgroundedAt: T0, now: T0 - MIN, timeoutMinutes: 5, appLockEnabled: true }),
    ).toBe(true);
  });
});

async function unlockedSession(extra: Record<string, string> = {}) {
  const ctx = createTestSession({
    initial: {
      "numo9.auth.refreshToken": "r",
      "numo9.auth.deviceId": "d",
      "numo9.auth.biometric": BIOMETRIC,
      ...extra,
    },
  });
  ctx.biometrics.marker = "m";
  await ctx.session.store.getState().restore();
  expect(ctx.session.store.getState().status).toBe("locked"); // cold start with the app lock on
  await ctx.session.store.getState().unlockWithBiometrics("Unlock Numo9");
  expect(ctx.session.store.getState().status).toBe("signedIn");
  return ctx;
}

describe("session background timeout", () => {
  test("default 5 min: 4 min away stays unlocked, 5 min away locks", async () => {
    const { session } = await unlockedSession();
    const s = () => session.store.getState();
    expect(s().lockTimeout).toBe(5);
    s().appBackgrounded(T0);
    s().appForegrounded(T0 + 4 * MIN);
    expect(s().status).toBe("signedIn");
    s().appBackgrounded(T0);
    s().appForegrounded(T0 + 5 * MIN);
    expect(s().status).toBe("locked");
  });

  test("the 1 / 15 min setting is stored in the keychain and respected", async () => {
    const { session, storage } = await unlockedSession();
    const s = () => session.store.getState();
    await s().setLockTimeout(15);
    expect(await storage.get("numo9.auth.lockTimeout")).toBe("15");
    s().appBackgrounded(T0);
    s().appForegrounded(T0 + 14 * MIN);
    expect(s().status).toBe("signedIn");
    await s().setLockTimeout(1);
    s().appBackgrounded(T0);
    s().appForegrounded(T0 + MIN);
    expect(s().status).toBe("locked");
  });

  test("a stored setting survives a restart; garbage falls back to 5", async () => {
    const a = await unlockedSession({ "numo9.auth.lockTimeout": "1" });
    expect(a.session.store.getState().lockTimeout).toBe(1);
    const b = await unlockedSession({ "numo9.auth.lockTimeout": "7" });
    expect(b.session.store.getState().lockTimeout).toBe(5);
  });

  test("without biometric unlock the app does not lock", async () => {
    const ctx = createTestSession({
      initial: { "numo9.auth.refreshToken": "r", "numo9.auth.deviceId": "d" },
    });
    await ctx.session.store.getState().restore();
    const s = () => ctx.session.store.getState();
    s().appBackgrounded(T0);
    s().appForegrounded(T0 + 60 * MIN);
    expect(s().status).toBe("signedIn");
  });

  test("SessionProvider follows AppState (background → active)", async () => {
    let listener: ((state: AppStateStatus) => void) | null = null;
    const spy = jest.spyOn(AppState, "addEventListener").mockImplementation((_type, handler) => {
      listener = handler as (state: AppStateStatus) => void;
      return { remove: jest.fn() } as unknown as ReturnType<typeof AppState.addEventListener>;
    });
    const { session } = await unlockedSession();
    const now = jest.spyOn(Date, "now");
    await render(
      <SessionProvider session={session} restore={false}>
        {null}
      </SessionProvider>,
      { wrapper: providersWrapper() },
    );
    now.mockReturnValue(T0);
    await act(async () => listener?.("background"));
    now.mockReturnValue(T0 + 6 * MIN);
    await act(async () => listener?.("active"));
    expect(session.store.getState().status).toBe("locked");
    now.mockRestore();
    spy.mockRestore();
  });
});
