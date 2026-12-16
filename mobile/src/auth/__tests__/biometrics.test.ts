// Y-01-T19: biometric enrolment, unlock and the invalidation rule ("new fingerprint forces the
// password").
import * as LocalAuthentication from "expo-local-authentication";
import * as SecureStore from "expo-secure-store";

import {
  biometricMethod,
  biometricSetChanged,
  canOfferBiometrics,
  decideBiometricUnlock,
  expoBiometrics,
} from "@/auth";
import { createTestSession, fakeBiometrics } from "@/test/auth";

type SecureMock = typeof SecureStore & {
  __clear(): void;
  __setAuthOutcome(o: "ok" | "cancel" | "lockout"): void;
  __invalidateBiometricItems(): void;
};
type LocalAuthMock = typeof LocalAuthentication & {
  __setState(s: Record<string, unknown>): void;
  __reset(): void;
};
const secure = SecureStore as SecureMock;
const local = LocalAuthentication as LocalAuthMock;

beforeEach(() => {
  secure.__clear();
  local.__reset();
});

const SNAP = { marker: "m-1", level: 3, types: [2] };

describe("the invalidation rule", () => {
  test("marker read back unchanged → unlocked; missing or different → invalidated (password)", () => {
    expect(decideBiometricUnlock(SNAP, { ok: true, value: "m-1" })).toBe("unlocked");
    expect(decideBiometricUnlock(SNAP, { ok: true, value: null })).toBe("invalidated");
    expect(decideBiometricUnlock(SNAP, { ok: true, value: "m-2" })).toBe("invalidated");
    expect(decideBiometricUnlock(SNAP, { ok: false, error: "cancelled" })).toBe("cancelled");
    expect(decideBiometricUnlock(SNAP, { ok: false, error: "lockout" })).toBe("lockout");
  });

  test("enrolled level / sensor changes are detected without a prompt", () => {
    const env = { hasHardware: true, isEnrolled: true, level: 3, types: [2] };
    expect(biometricSetChanged(SNAP, env)).toBe(false);
    expect(biometricSetChanged(SNAP, { ...env, isEnrolled: false })).toBe(true);
    expect(biometricSetChanged(SNAP, { ...env, level: 2 })).toBe(true);
    expect(biometricSetChanged(SNAP, { ...env, types: [1, 2] })).toBe(true);
    expect(biometricSetChanged(SNAP, { ...env, hasHardware: false })).toBe(true);
  });

  test("offer only with an enrolled biometric; names per platform", () => {
    expect(canOfferBiometrics({ hasHardware: true, isEnrolled: true, level: 2, types: [1] })).toBe(
      true,
    );
    expect(canOfferBiometrics({ hasHardware: true, isEnrolled: false, level: 0, types: [1] })).toBe(
      false,
    );
    expect(canOfferBiometrics({ hasHardware: true, isEnrolled: true, level: 1, types: [] })).toBe(
      false,
    );
    expect(biometricMethod({ types: [2] }, "ios")).toBe("faceId");
    expect(biometricMethod({ types: [1] }, "ios")).toBe("touchId");
    expect(biometricMethod({ types: [1, 2] }, "android")).toBe("fingerprint");
    expect(biometricMethod({ types: [2] }, "android")).toBe("face");
    expect(biometricMethod(null, "android")).toBe("other");
  });
});

describe("expo adapter (keychain item behind the current biometric set)", () => {
  test("the marker is written and read with requireAuthentication, this device only", async () => {
    await expect(expoBiometrics.writeMarker("m-1", "Confirm")).resolves.toEqual({ ok: true });
    const options = (SecureStore.setItemAsync as jest.Mock).mock.calls.at(-1)?.[2];
    expect(options).toMatchObject({
      requireAuthentication: true,
      keychainAccessible: SecureStore.WHEN_PASSCODE_SET_THIS_DEVICE_ONLY,
    });
    await expect(expoBiometrics.readMarker("Unlock Numo9")).resolves.toEqual({
      ok: true,
      value: "m-1",
    });
  });

  test("a new fingerprint (keychain item invalidated) reads null; cancel / lockout are failures", async () => {
    await expoBiometrics.writeMarker("m-1", "Confirm");
    secure.__setAuthOutcome("cancel");
    await expect(expoBiometrics.readMarker("p")).resolves.toEqual({
      ok: false,
      error: "cancelled",
    });
    secure.__setAuthOutcome("lockout");
    await expect(expoBiometrics.readMarker("p")).resolves.toEqual({ ok: false, error: "lockout" });
    secure.__setAuthOutcome("ok");
    secure.__invalidateBiometricItems();
    await expect(expoBiometrics.readMarker("p")).resolves.toEqual({ ok: true, value: null });
  });

  test("environment from expo-local-authentication; device passcode prompt allows the fallback", async () => {
    await expect(expoBiometrics.environment()).resolves.toEqual({
      hasHardware: true,
      isEnrolled: true,
      level: 3,
      types: [2],
    });
    await expoBiometrics.confirmWithDevicePasscode("Unlock Numo9", "Cancel");
    expect(LocalAuthentication.authenticateAsync).toHaveBeenLastCalledWith({
      promptMessage: "Unlock Numo9",
      cancelLabel: "Cancel",
      disableDeviceFallback: false,
    });
    local.__setState({ result: { success: false, error: "user_cancel" } });
    await expect(expoBiometrics.confirm("x", "Cancel")).resolves.toEqual({
      ok: false,
      error: "cancelled",
    });
  });
});

describe("session: enrol → unlock → biometric set changed", () => {
  async function signedInSession() {
    const ctx = createTestSession({
      initial: {
        "numo9.auth.refreshToken": "r",
        "numo9.auth.deviceId": "d",
        "numo9.auth.email": "dana@maple.ca",
      },
    });
    await ctx.session.store.getState().restore();
    return ctx;
  }

  test("enrol stores the snapshot in the keychain and a marker behind the biometric", async () => {
    const { session, storage, biometrics } = await signedInSession();
    await expect(session.store.getState().enableBiometrics("Confirm", "Cancel")).resolves.toBe(
      "enabled",
    );
    const snap = JSON.parse((await storage.get("numo9.auth.biometric")) ?? "{}");
    expect(snap).toEqual({ marker: biometrics.marker, level: 3, types: [2] });
    expect(session.store.getState().biometricEnabled).toBe(true);
  });

  test("new fingerprint (marker unreadable) → invalidated: biometric unlock off, password required", async () => {
    const { session, storage, biometrics } = await signedInSession();
    await session.store.getState().enableBiometrics("Confirm", "Cancel");
    session.store.setState({ status: "locked" });
    biometrics.invalidate();
    await expect(session.store.getState().unlockWithBiometrics("Unlock")).resolves.toBe(
      "invalidated",
    );
    const s = session.store.getState();
    expect(s.status).toBe("locked");
    expect(s.passwordRequired).toBe(true);
    expect(s.biometricEnabled).toBe(false);
    expect(await storage.get("numo9.auth.biometric")).toBeNull();
    // The device passcode is no way around it.
    await expect(session.store.getState().unlockWithDevicePasscode("p", "c")).resolves.toBe(
      "unavailable",
    );
    expect(session.store.getState().status).toBe("locked");
  });

  test("enrolled level changed (detected without a prompt) → invalidated", async () => {
    const { session, biometrics } = await signedInSession();
    await session.store.getState().enableBiometrics("Confirm", "Cancel");
    biometrics.env = { ...biometrics.env, types: [1, 2] };
    const before = biometrics.prompts.length;
    await expect(session.store.getState().unlockWithBiometrics("Unlock")).resolves.toBe(
      "invalidated",
    );
    expect(biometrics.prompts.length).toBe(before); // no prompt shown
  });

  test("restart after the change: locked with the password required", async () => {
    const biometrics = fakeBiometrics({ types: [1] });
    const ctx = createTestSession({
      biometrics,
      initial: { "numo9.auth.refreshToken": "r", "numo9.auth.biometric": JSON.stringify(SNAP) },
    });
    await ctx.session.store.getState().restore();
    expect(ctx.session.store.getState()).toMatchObject({
      status: "locked",
      passwordRequired: true,
    });
  });

  test("lockout → the device passcode may unlock", async () => {
    const { session, biometrics } = await signedInSession();
    await session.store.getState().enableBiometrics("Confirm", "Cancel");
    session.store.setState({ status: "locked" });
    biometrics.outcome = "lockout";
    await expect(session.store.getState().unlockWithBiometrics("Unlock")).resolves.toBe("lockout");
    expect(session.store.getState().biometricLockedOut).toBe(true);
    await expect(session.store.getState().unlockWithDevicePasscode("p", "c")).resolves.toBe(
      "unlocked",
    );
    expect(session.store.getState().status).toBe("signedIn");
  });

  test("sign-out deletes the marker and the snapshot", async () => {
    const { session, storage, biometrics } = await signedInSession();
    await session.store.getState().enableBiometrics("Confirm", "Cancel");
    await session.store.getState().signOut("session_ended");
    expect(biometrics.marker).toBeNull();
    expect(await storage.get("numo9.auth.biometric")).toBeNull();
  });
});
