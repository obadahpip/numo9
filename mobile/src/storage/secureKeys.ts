// Y-01-T22: the default SecureKeyProvider on expo-secure-store.
//
// AFTER_FIRST_UNLOCK so the background flush of the send queue (expo-background-task) can open
// the encrypted queue while the phone is locked; THIS_DEVICE_ONLY so the key never leaves the
// device in a backup (a restored phone starts with an empty cache and queue, by design).
import * as SecureStore from "expo-secure-store";

import type { SecureKeyProvider } from "./contracts";

const OPTIONS: SecureStore.SecureStoreOptions = {
  keychainAccessible: SecureStore.AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY,
};

export const expoSecureKeyProvider: SecureKeyProvider = {
  getItem: async (key) => (await SecureStore.getItemAsync(key, OPTIONS)) ?? null,
  setItem: (key, value) => SecureStore.setItemAsync(key, value, OPTIONS),
  deleteItem: (key) => SecureStore.deleteItemAsync(key, OPTIONS),
};

/** An in-memory provider (tests, or a device whose keychain is unavailable). */
export function memorySecureKeyProvider(initial: Record<string, string> = {}): SecureKeyProvider {
  const items = new Map(Object.entries(initial));
  return {
    getItem: async (key) => items.get(key) ?? null,
    setItem: async (key, value) => {
      items.set(key, value);
    },
    deleteItem: async (key) => {
      items.delete(key);
    },
  };
}
