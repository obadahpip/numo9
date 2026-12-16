// Y-01-T18: what the auth layer keeps on the phone — ONLY in the keychain / Android Keystore
// (expo-secure-store), never in AsyncStorage or plain MMKV.
//
//   refresh token          the sign-in (rotates on every refresh; the access token stays in memory)
//   installation id        the device_id sent to POST /api/v1/mobile/devices (kept at sign-out)
//   registered device id   the device's public id, for DELETE /api/v1/mobile/devices/{id}
//   account email          shown on the unlock screen, used for the password fallback
//   app-lock settings      biometric unlock on/off, its enrolment snapshot, background timeout
//
// AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY: the send queue's background flush can refresh while the
// phone is locked, and nothing leaves the device in a backup (a restored phone signs in again).
import * as SecureStore from "expo-secure-store";

export interface SecureStorage {
  get(key: string): Promise<string | null>;
  set(key: string, value: string): Promise<void>;
  remove(key: string): Promise<void>;
}

/** Keys (SecureStore allows `A–Z a–z 0–9 . - _`). */
export const KEYS = {
  refreshToken: "numo9.auth.refreshToken",
  installationId: "numo9.auth.installationId",
  deviceId: "numo9.auth.deviceId",
  email: "numo9.auth.email",
  biometric: "numo9.auth.biometric",
  biometricDeclined: "numo9.auth.biometricDeclined",
  lockTimeout: "numo9.auth.lockTimeout",
} as const;

/** Everything a sign-out removes (the installation id stays: it names this installation). */
export const SESSION_KEYS: readonly string[] = [
  KEYS.refreshToken,
  KEYS.deviceId,
  KEYS.email,
  KEYS.biometric,
  KEYS.biometricDeclined,
  KEYS.lockTimeout,
];

const OPTIONS: SecureStore.SecureStoreOptions = {
  keychainAccessible: SecureStore.AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY,
};

export const expoSecureStorage: SecureStorage = {
  get: (key) => SecureStore.getItemAsync(key, OPTIONS),
  set: (key, value) => SecureStore.setItemAsync(key, value, OPTIONS),
  remove: (key) => SecureStore.deleteItemAsync(key, OPTIONS),
};

/** In-memory storage (tests, previews). */
export function memoryStorage(initial: Record<string, string> = {}): SecureStorage & {
  snapshot(): Record<string, string>;
} {
  const items = new Map(Object.entries(initial));
  return {
    get: async (key) => items.get(key) ?? null,
    set: async (key, value) => {
      items.set(key, value);
    },
    remove: async (key) => {
      items.delete(key);
    },
    snapshot: () => Object.fromEntries(items),
  };
}

export async function clearSession(storage: SecureStorage): Promise<void> {
  await Promise.all(SESSION_KEYS.map((key) => storage.remove(key)));
}
