// Y-01-T18 (+ T16, T17, T19): the session store (zustand) and the default session of the app.
//
// States:
//   restoring       start-up: reading the keychain (a few ms; screens show nothing / splash)
//   signedOut       no refresh token on this phone → sign-in screen
//   needsTwoFactor  email + password accepted, the authenticator code is missing → 2FA screen
//   locked          a session exists but the app lock is on (cold start or background timeout
//                   with biometric unlock enabled) → unlock screen
//   signedIn        the app can call the API
//
// The password of a pending sign-in (2FA, email verification) is kept in memory only, in this
// closure (not in the store's state), until the sign-in completes or is cancelled.
import * as Crypto from "expo-crypto";
import { createStore, type StoreApi } from "zustand/vanilla";

import { clientHeaderValue, resolveApiBaseUrl } from "@/api";
import { FALLBACK_LOCALE, type MobileLocale } from "@/i18n";

import {
  biometricMethod,
  biometricSetChanged,
  canOfferBiometrics,
  decideBiometricUnlock,
  expoBiometrics,
  parseSnapshot,
  type BiometricFailure,
  type BiometricMethod,
  type Biometrics,
  type BiometricSnapshot,
  type UnlockDecision,
} from "./biometrics";
import { deviceRegistration } from "./device";
import { AuthError } from "./errors";
import { createAuthHttp, type AuthHttp, type TokenResponse } from "./http";
import { parseLockTimeout, shouldLock, type LockTimeoutMinutes } from "./lock";
import { runSignOutHooks, type SignOutReason } from "./signOutHooks";
import { clearSession, expoSecureStorage, KEYS, type SecureStorage } from "./storage";
import { createTokenManager, type TokenManager } from "./tokens";

export type SessionStatus = "restoring" | "signedOut" | "needsTwoFactor" | "locked" | "signedIn";

/** Where a sign-in attempt landed (errors are thrown as AuthError). */
export type SignInOutcome = "signedIn" | "needsTwoFactor" | "verifyEmail";

export interface SessionState {
  status: SessionStatus;
  /** The signed-in (or signing-in) person's email. */
  email: string | null;
  /** The address waiting for verification (the "Verify your email" screen). */
  verifyEmail: string | null;
  /** Ask "Use Face ID next time?" — once, after a full sign-in on this phone. */
  offerBiometrics: boolean;
  biometricEnabled: boolean;
  /** The phone has a sensor with an enrolled face / finger. */
  biometricAvailable: boolean;
  /** Face ID, Touch ID, fingerprint… (for the texts). */
  biometricMethod: BiometricMethod;
  lockTimeout: LockTimeoutMinutes;
  /** Locked and biometric unlock is no longer valid (biometric set changed): password only. */
  passwordRequired: boolean;
  /** The last biometric attempt hit the OS lockout: the device passcode may be offered. */
  biometricLockedOut: boolean;
  /** Why the previous session ended when the person did not sign out themselves. */
  endedReason: SignOutReason | null;
}

export interface SessionActions {
  restore(): Promise<void>;
  signIn(email: string, password: string): Promise<SignInOutcome>;
  submitTwoFactor(code: string): Promise<SignInOutcome>;
  cancelTwoFactor(): void;
  /** Ask again for the verification email (re-posts the sign-in: the backend sends a new link). */
  resendVerification(): Promise<SignInOutcome>;
  cancelVerification(): void;
  signOut(reason?: SignOutReason): Promise<void>;
  enableBiometrics(prompt: string, cancelLabel: string): Promise<"enabled" | BiometricFailure>;
  declineBiometrics(): Promise<void>;
  disableBiometrics(): Promise<void>;
  unlockWithBiometrics(prompt: string): Promise<UnlockDecision>;
  unlockWithDevicePasscode(
    prompt: string,
    cancelLabel: string,
  ): Promise<"unlocked" | BiometricFailure>;
  unlockWithPassword(password: string): Promise<SignInOutcome>;
  setLockTimeout(minutes: LockTimeoutMinutes): Promise<void>;
  appBackgrounded(at?: number): void;
  appForegrounded(at?: number): void;
}

export type SessionStore = StoreApi<SessionState & SessionActions>;

export interface Session {
  store: SessionStore;
  /** The TokenProvider for createApiClient (src/api). */
  tokens: TokenManager;
  http: AuthHttp;
  /** The app's language, for the backend's translated error texts (Accept-Language). */
  setLocale(locale: MobileLocale): void;
}

export interface SessionOptions {
  storage?: SecureStorage;
  biometrics?: Biometrics;
  http?: AuthHttp;
  baseUrl?: string;
  clientHeader?: string;
  fetch?: (request: Request) => Promise<Response>;
  now?: () => number;
}

const INITIAL: SessionState = {
  status: "restoring",
  email: null,
  verifyEmail: null,
  offerBiometrics: false,
  biometricEnabled: false,
  biometricAvailable: false,
  biometricMethod: "other",
  lockTimeout: 5,
  passwordRequired: false,
  biometricLockedOut: false,
  endedReason: null,
};

export function createSession(options: SessionOptions = {}): Session {
  const storage = options.storage ?? expoSecureStorage;
  const biometrics = options.biometrics ?? expoBiometrics;
  const now = options.now ?? (() => Date.now());
  let locale: MobileLocale = FALLBACK_LOCALE;
  const http =
    options.http ??
    createAuthHttp({
      baseUrl: options.baseUrl ?? resolveApiBaseUrl(),
      clientHeader: options.clientHeader ?? clientHeaderValue(),
      locale: () => locale,
      fetch: options.fetch,
    });

  /** Email + password of a sign-in waiting for its code or for the email verification. */
  let pending: { email: string; password: string } | null = null;
  let backgroundedAt: number | null = null;

  /** Where "Cancel" on the 2FA screen goes back to (the unlock screen keeps its session). */
  let twoFactorFrom: SessionStatus = "signedOut";

  const tokens = createTokenManager({
    http,
    storage,
    now,
    onSessionEnded: () => {
      const { status, signOut } = store.getState();
      if (status !== "signedOut" && status !== "restoring") void signOut("session_ended");
    },
  });

  const biometricEnvironment = async () => {
    try {
      return await biometrics.environment();
    } catch {
      return null;
    }
  };

  const registerDevice = async () => {
    try {
      const token = await tokens.getAccessToken();
      if (token === null) return;
      const device = await http.registerDevice(token, await deviceRegistration(storage));
      await storage.set(KEYS.deviceId, device.id);
    } catch {
      // Not fatal: the app works without it (no push, not listed in "Your devices"); the next
      // sign-in or start registers again.
    }
  };

  const completeSignIn = async (email: string, issued: TokenResponse) => {
    pending = null;
    await tokens.setTokens(issued);
    await storage.set(KEYS.email, email);
    await registerDevice();
    const [env, declined] = await Promise.all([
      biometricEnvironment(),
      storage.get(KEYS.biometricDeclined),
    ]);
    const available = env !== null && canOfferBiometrics(env);
    const { biometricEnabled } = store.getState();
    store.setState({
      status: "signedIn",
      email,
      verifyEmail: null,
      biometricAvailable: available,
      biometricMethod: biometricMethod(env),
      offerBiometrics: available && !biometricEnabled && declined === null,
      passwordRequired: false,
      biometricLockedOut: false,
      endedReason: null,
    });
  };

  const passwordSignIn = async (
    email: string,
    password: string,
    otp?: string,
  ): Promise<SignInOutcome> => {
    let issued: TokenResponse;
    try {
      issued = await http.passwordGrant({ email, password, otp });
    } catch (error) {
      if (error instanceof AuthError && error.kind === "mfa_required") {
        pending = { email, password };
        const from = store.getState().status;
        if (from !== "needsTwoFactor") twoFactorFrom = from === "locked" ? "locked" : "signedOut";
        store.setState({ status: "needsTwoFactor", email });
        return "needsTwoFactor";
      }
      if (error instanceof AuthError && error.kind === "email_unverified") {
        pending = { email, password };
        store.setState({ verifyEmail: email });
        return "verifyEmail";
      }
      throw error;
    }
    await completeSignIn(email, issued);
    return "signedIn";
  };

  const invalidateBiometrics = async () => {
    await storage.remove(KEYS.biometric);
    await biometrics.deleteMarker();
    store.setState({ biometricEnabled: false, passwordRequired: true, biometricLockedOut: false });
  };

  const snapshot = async (): Promise<BiometricSnapshot | null> =>
    parseSnapshot(await storage.get(KEYS.biometric));

  const store: SessionStore = createStore<SessionState & SessionActions>()((set, get) => ({
    ...INITIAL,

    async restore() {
      const [refresh, email, bio, timeout, env] = await Promise.all([
        storage.get(KEYS.refreshToken),
        storage.get(KEYS.email),
        snapshot(),
        storage.get(KEYS.lockTimeout),
        biometricEnvironment(),
      ]);
      const available = env !== null && canOfferBiometrics(env);
      if (refresh === null) {
        set({
          ...INITIAL,
          status: "signedOut",
          biometricAvailable: available,
          biometricMethod: biometricMethod(env),
        });
        return;
      }
      set({
        status: bio !== null ? "locked" : "signedIn",
        email,
        biometricEnabled: bio !== null,
        biometricAvailable: available,
        biometricMethod: biometricMethod(env),
        lockTimeout: parseLockTimeout(timeout),
        passwordRequired: bio !== null && (env === null || biometricSetChanged(bio, env)),
      });
      if ((await storage.get(KEYS.deviceId)) === null && bio === null) void registerDevice();
    },

    signIn: (email, password) => passwordSignIn(email.trim(), password),

    async submitTwoFactor(code) {
      if (pending === null) {
        set({ status: "signedOut" });
        throw new AuthError({ kind: "session_ended", status: 0 });
      }
      return passwordSignIn(pending.email, pending.password, code);
    },

    cancelTwoFactor() {
      pending = null;
      set({ status: twoFactorFrom });
    },

    async resendVerification() {
      if (pending === null) throw new AuthError({ kind: "session_ended", status: 0 });
      return passwordSignIn(pending.email, pending.password);
    },

    cancelVerification() {
      pending = null;
      set({ verifyEmail: null });
    },

    async signOut(reason = "user") {
      if (reason === "user") {
        // Revoke this device's sign-in on the server (every token of its refresh-token family).
        try {
          const [deviceId, refresh] = await Promise.all([
            storage.get(KEYS.deviceId),
            storage.get(KEYS.refreshToken),
          ]);
          const token = deviceId !== null ? await tokens.getAccessToken() : null;
          if (deviceId !== null && token !== null) await http.revokeDevice(token, deviceId);
          else if (refresh !== null) await http.revokeRefreshToken(refresh);
        } catch {
          // Offline: the tokens are deleted here anyway; the device stays in the web's session
          // list until it is ended there or the refresh token expires.
        }
      }
      pending = null;
      backgroundedAt = null;
      tokens.forget();
      await biometrics.deleteMarker();
      await clearSession(storage);
      set({
        ...INITIAL,
        status: "signedOut",
        biometricAvailable: get().biometricAvailable,
        biometricMethod: get().biometricMethod,
        endedReason: reason === "user" ? null : reason,
      });
      await runSignOutHooks(reason);
    },

    async enableBiometrics(prompt, cancelLabel) {
      const env = await biometricEnvironment();
      if (env === null || !canOfferBiometrics(env)) return "unavailable";
      const confirmed = await biometrics.confirm(prompt, cancelLabel);
      if (!confirmed.ok) return confirmed.error;
      const marker = Crypto.randomUUID();
      const written = await biometrics.writeMarker(marker, prompt);
      if (!written.ok) return written.error;
      const record: BiometricSnapshot = { marker, level: env.level, types: env.types };
      await storage.set(KEYS.biometric, JSON.stringify(record));
      await storage.remove(KEYS.biometricDeclined);
      set({
        biometricEnabled: true,
        biometricAvailable: true,
        biometricMethod: biometricMethod(env),
        offerBiometrics: false,
        passwordRequired: false,
      });
      return "enabled";
    },

    async declineBiometrics() {
      await storage.set(KEYS.biometricDeclined, "1");
      set({ offerBiometrics: false });
    },

    async disableBiometrics() {
      await storage.remove(KEYS.biometric);
      await biometrics.deleteMarker();
      set({ biometricEnabled: false, passwordRequired: false });
    },

    async unlockWithBiometrics(prompt) {
      const bio = await snapshot();
      if (bio === null) {
        set({ passwordRequired: true });
        return "invalidated";
      }
      const env = await biometricEnvironment();
      if (env === null || biometricSetChanged(bio, env)) {
        await invalidateBiometrics();
        return "invalidated";
      }
      const decision = decideBiometricUnlock(bio, await biometrics.readMarker(prompt));
      if (decision === "unlocked") {
        backgroundedAt = null;
        set({ status: "signedIn", biometricLockedOut: false });
      } else if (decision === "invalidated") {
        await invalidateBiometrics();
      } else {
        set({ biometricLockedOut: decision === "lockout" });
      }
      return decision;
    },

    async unlockWithDevicePasscode(prompt, cancelLabel) {
      // Only after the OS locked the biometric sensor out, and never once the biometric set is
      // known to have changed (that case needs the Numo9 password).
      const { passwordRequired, biometricLockedOut } = get();
      if (passwordRequired || !biometricLockedOut) return "unavailable";
      const result = await biometrics.confirmWithDevicePasscode(prompt, cancelLabel);
      if (!result.ok) return result.error;
      backgroundedAt = null;
      set({ status: "signedIn", biometricLockedOut: false });
      return "unlocked";
    },

    async unlockWithPassword(password) {
      const email = get().email ?? (await storage.get(KEYS.email));
      if (email === null) {
        await get().signOut("session_ended");
        throw new AuthError({ kind: "session_ended", status: 0 });
      }
      backgroundedAt = null;
      return passwordSignIn(email, password);
    },

    async setLockTimeout(minutes) {
      await storage.set(KEYS.lockTimeout, String(minutes));
      set({ lockTimeout: minutes });
    },

    appBackgrounded(at = now()) {
      if (get().status === "signedIn") backgroundedAt = at;
    },

    appForegrounded(at = now()) {
      const { status, lockTimeout, biometricEnabled } = get();
      if (
        status === "signedIn" &&
        shouldLock({
          backgroundedAt,
          now: at,
          timeoutMinutes: lockTimeout,
          appLockEnabled: biometricEnabled,
        })
      ) {
        set({ status: "locked", passwordRequired: false, biometricLockedOut: false });
      }
      backgroundedAt = null;
    },
  }));

  return {
    store,
    tokens,
    http,
    setLocale(next) {
      locale = next;
    },
  };
}

let defaultSession: Session | null = null;

/** The app's session (expo-secure-store, expo-local-authentication, the configured API). */
export function appSession(): Session {
  defaultSession ??= createSession();
  return defaultSession;
}
