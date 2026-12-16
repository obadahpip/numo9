// Y-01-T16…T19: sign-in, session, tokens and app lock — import from "@/auth".
import type { TokenProvider } from "@/api";

import { appSession } from "./session";

export {
  createSession,
  appSession,
  type Session,
  type SessionActions,
  type SessionOptions,
  type SessionState,
  type SessionStatus,
  type SessionStore,
  type SignInOutcome,
} from "./session";
export {
  SessionProvider,
  useSession,
  useSessionContext,
  type SessionProviderProps,
} from "./SessionProvider";
export { registerSignOutHook, type SignOutHook, type SignOutReason } from "./signOutHooks";
export { createTokenManager, type TokenManager, type TokenManagerOptions } from "./tokens";
export { AuthError, minutesToWait, type AuthErrorKind } from "./errors";
export {
  createAuthHttp,
  type AuthHttp,
  type DeviceRegistration,
  type PasswordGrant,
  type RegisteredDevice,
  type TokenResponse,
} from "./http";
export { expoSecureStorage, memoryStorage, type SecureStorage } from "./storage";
export {
  biometricMethod,
  canOfferBiometrics,
  biometricSetChanged,
  decideBiometricUnlock,
  expoBiometrics,
  type BiometricEnvironment,
  type BiometricFailure,
  type BiometricMethod,
  type Biometrics,
  type BiometricSnapshot,
  type UnlockDecision,
} from "./biometrics";
export {
  DEFAULT_LOCK_TIMEOUT,
  LOCK_TIMEOUT_OPTIONS,
  shouldLock,
  type LockTimeoutMinutes,
} from "./lock";
export { OAUTH_CLIENT_ID } from "./config";

/**
 * The app's TokenProvider for createApiClient({ tokens: tokenProvider }) — the default session's
 * token manager (keychain refresh token, rotation, single-flight refresh, sign-out on refusal).
 */
export const tokenProvider: TokenProvider = {
  getAccessToken: () => appSession().tokens.getAccessToken(),
  refresh: () => appSession().tokens.refresh(),
  onAuthFailure: () => appSession().tokens.onAuthFailure(),
};
