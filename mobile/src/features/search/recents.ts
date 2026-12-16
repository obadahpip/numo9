// Y-02-T43: recent searches, per person and organisation, on the phone only — encrypted MMKV
// `numo9.search-recents` (key `<user>:<org>`), newest first, at most RECENT_MAX, deduplicated
// (case-insensitive). Forgotten at sign-out (another person may sign in next).
import { useCallback, useEffect, useState } from "react";

import { registerSignOutHook } from "@/auth/signOutHooks";
import { currentUserId } from "@/query";
import { openEncryptedStorage } from "@/storage";

export const RECENTS_STORE_ID = "numo9.search-recents";
export const RECENT_MAX = 8;

const keyOf = (orgId: string) => `${currentUserId()}:${orgId}`;

export async function loadRecents(orgId: string): Promise<string[]> {
  try {
    const store = await openEncryptedStorage(RECENTS_STORE_ID);
    const raw = store.getString(keyOf(orgId));
    const parsed: unknown = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed.filter((q): q is string => typeof q === "string") : [];
  } catch {
    return [];
  }
}

export async function saveRecent(orgId: string, query: string): Promise<string[]> {
  const q = query.trim();
  if (!q) return loadRecents(orgId);
  const next = [
    q,
    ...(await loadRecents(orgId)).filter((r) => r.toLowerCase() !== q.toLowerCase()),
  ].slice(0, RECENT_MAX);
  try {
    (await openEncryptedStorage(RECENTS_STORE_ID)).set(keyOf(orgId), JSON.stringify(next));
  } catch {
    // The phone's storage is unavailable: recents are a convenience, never an error.
  }
  return next;
}

export async function clearRecents(orgId?: string): Promise<void> {
  try {
    const store = await openEncryptedStorage(RECENTS_STORE_ID);
    if (orgId) store.remove(keyOf(orgId));
    else store.clearAll();
  } catch {
    // nothing stored
  }
}

registerSignOutHook(() => clearRecents());

/** The organisation's recents + add / clear. */
export function useRecents(orgId: string | null) {
  const [loaded, setLoaded] = useState<{ orgId: string | null; recents: string[] }>({
    orgId: null,
    recents: [],
  });
  useEffect(() => {
    let live = true;
    if (orgId) void loadRecents(orgId).then((r) => live && setLoaded({ orgId, recents: r }));
    return () => {
      live = false;
    };
  }, [orgId]);
  const recents = loaded.orgId === orgId ? loaded.recents : [];
  const setRecents = useCallback((next: string[]) => setLoaded({ orgId, recents: next }), [orgId]);
  const add = useCallback(
    async (query: string) => {
      if (orgId) setRecents(await saveRecent(orgId, query));
    },
    [orgId, setRecents],
  );
  const clear = useCallback(async () => {
    if (!orgId) return;
    await clearRecents(orgId);
    setRecents([]);
  }, [orgId, setRecents]);
  return { recents, add, clear };
}
