// Y-01-T18 / T19: native modules of the auth layer, for every Jest file.
// - expo-secure-store: an in-memory keychain. Items written with `requireAuthentication` live
//   apart and behave like the real ones: reading them "shows the prompt" (outcome set with
//   __setMockAuthOutcome), and __invalidateBiometricItems() drops them the way a new fingerprint
//   invalidates the keychain item (the read then returns null). Same exports as the data layer's
//   mock (21-data-layer.ts), so either file can be loaded last.
// - expo-local-authentication: a phone with Face ID enrolled; tests change it with __setState.
type MockAuthOutcome = "ok" | "cancel" | "lockout";
type MockSecureOptions = { requireAuthentication?: boolean } | undefined;

jest.mock("expo-secure-store", () => {
  const items = new Map<string, string>();
  const authItems = new Map<string, string>();
  let outcome: MockAuthOutcome = "ok";
  const prompt = () => {
    if (outcome === "cancel") throw new Error("User canceled the authentication");
    if (outcome === "lockout") throw new Error("Biometry is locked out (too many attempts)");
  };
  const store = (options: MockSecureOptions) =>
    options?.requireAuthentication ? authItems : items;
  return {
    AFTER_FIRST_UNLOCK: 0,
    AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY: 1,
    ALWAYS: 2,
    WHEN_PASSCODE_SET_THIS_DEVICE_ONLY: 3,
    ALWAYS_THIS_DEVICE_ONLY: 4,
    WHEN_UNLOCKED: 5,
    WHEN_UNLOCKED_THIS_DEVICE_ONLY: 6,
    isAvailableAsync: async () => true,
    canUseBiometricAuthentication: () => true,
    getItemAsync: jest.fn(async (key: string, options?: MockSecureOptions) => {
      if (options?.requireAuthentication) prompt();
      return store(options).get(key) ?? null;
    }),
    setItemAsync: jest.fn(async (key: string, value: string, options?: MockSecureOptions) => {
      store(options).set(key, value);
    }),
    deleteItemAsync: jest.fn(async (key: string, options?: MockSecureOptions) => {
      store(options).delete(key);
    }),
    getItem: (key: string) => items.get(key) ?? null,
    setItem: (key: string, value: string) => {
      items.set(key, value);
    },
    __clear: () => {
      items.clear();
      authItems.clear();
      outcome = "ok";
    },
    __setMockAuthOutcome: (next: MockAuthOutcome) => {
      outcome = next;
    },
    __invalidateBiometricItems: () => authItems.clear(),
    __items: () => ({ plain: Object.fromEntries(items), auth: Object.fromEntries(authItems) }),
  };
});

interface MockLocalAuthState {
  hasHardware: boolean;
  isEnrolled: boolean;
  level: number;
  types: number[];
  result: { success: true } | { success: false; error: string };
}

jest.mock("expo-local-authentication", () => {
  const initial: MockLocalAuthState = {
    hasHardware: true,
    isEnrolled: true,
    level: 3,
    types: [2],
    result: { success: true },
  };
  let state = { ...initial };
  return {
    AuthenticationType: { FINGERPRINT: 1, FACIAL_RECOGNITION: 2, IRIS: 3 },
    SecurityLevel: { NONE: 0, SECRET: 1, BIOMETRIC: 2, BIOMETRIC_WEAK: 2, BIOMETRIC_STRONG: 3 },
    hasHardwareAsync: jest.fn(async () => state.hasHardware),
    isEnrolledAsync: jest.fn(async () => state.isEnrolled),
    getEnrolledLevelAsync: jest.fn(async () => state.level),
    supportedAuthenticationTypesAsync: jest.fn(async () => state.types),
    authenticateAsync: jest.fn(async () => state.result),
    cancelAuthenticate: jest.fn(async () => undefined),
    __setState: (next: Partial<MockLocalAuthState>) => {
      state = { ...state, ...next };
    },
    __reset: () => {
      state = { ...initial };
    },
  };
});
