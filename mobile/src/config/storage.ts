/**
 * Y-01-T31 / T29: small plain (unencrypted) device stores for non-secret platform settings — the
 * cached remote config and the privacy-mode switch. MMKV on the device; Jest replaces this module
 * with an in-memory store (src/test/setup/30-platform.ts) so tests never load the native module.
 */
import { createMMKV } from "react-native-mmkv";

export interface KeyValueStore {
  getString(key: string): string | undefined;
  set(key: string, value: string): void;
}

const stores = new Map<string, KeyValueStore>();

function memoryStore(): KeyValueStore {
  const memory = new Map<string, string>();
  return { getString: (key) => memory.get(key), set: (key, value) => void memory.set(key, value) };
}

/** One store per id, created on first use; memory only if MMKV is unavailable. */
export function deviceStore(id: string): KeyValueStore {
  let store = stores.get(id);
  if (!store) {
    try {
      store = createMMKV({ id });
    } catch {
      store = memoryStore();
    }
    stores.set(id, store);
  }
  return store;
}
