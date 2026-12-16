// Y-01-T22: TanStack Query persister on the encrypted MMKV instance "numo9.query-cache".
// Writes are throttled (one write per `throttleMs` while the cache changes).
import type { PersistedClient, Persister } from "@tanstack/react-query-persist-client";

import { openEncryptedStorage, type MMKV } from "@/storage";

export const QUERY_CACHE_STORAGE_ID = "numo9.query-cache";
export const PERSISTED_CLIENT_KEY = "client";

export function openQueryCacheStorage(): Promise<MMKV> {
  return openEncryptedStorage(QUERY_CACHE_STORAGE_ID);
}

export interface MMKVPersister extends Persister {
  /** Write the pending throttled save now. */
  flush(): void;
}

export function createMMKVPersister(storage: MMKV, { throttleMs = 1_000 } = {}): MMKVPersister {
  let pending: PersistedClient | null = null;
  let timer: ReturnType<typeof setTimeout> | null = null;
  const flush = () => {
    if (timer) clearTimeout(timer);
    timer = null;
    if (!pending) return;
    storage.set(PERSISTED_CLIENT_KEY, JSON.stringify(pending));
    pending = null;
  };
  return {
    persistClient(client) {
      pending = client;
      if (throttleMs <= 0) flush();
      else timer ??= setTimeout(flush, throttleMs);
    },
    restoreClient() {
      const raw = storage.getString(PERSISTED_CLIENT_KEY);
      if (!raw) return undefined;
      try {
        return JSON.parse(raw) as PersistedClient;
      } catch {
        storage.remove(PERSISTED_CLIENT_KEY);
        return undefined;
      }
    },
    removeClient() {
      pending = null;
      if (timer) clearTimeout(timer);
      timer = null;
      storage.remove(PERSISTED_CLIENT_KEY);
    },
    flush,
  };
}

let activePersister: MMKVPersister | null = null;

/** The persister QueryProvider uses (purgeAll removes what it saved). */
export function setActivePersister(persister: MMKVPersister | null): void {
  activePersister = persister;
}

export function getActivePersister(): MMKVPersister | null {
  return activePersister;
}
