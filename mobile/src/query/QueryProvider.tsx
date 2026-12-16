// Y-01-T22: the query layer for the app tree.
//
//   <QueryProvider>…</QueryProvider>          // app/_layout.tsx
//
// Restores the encrypted persisted cache before the first query runs (instant start, ADR-0024
// "speed cache"), then saves it as the cache changes. If the secure store or the storage cannot
// be opened the app runs with an in-memory cache (never blocks start). Queries with
// `meta: { persist: false }` are never written to disk.
import { QueryClientProvider, type Query, type QueryClient } from "@tanstack/react-query";
import { PersistQueryClientProvider } from "@tanstack/react-query-persist-client";
import Constants from "expo-constants";
import { useEffect, useState, type ReactNode } from "react";

import { startConnectivity } from "@/net/connectivity";

import { getQueryClient } from "./client";
import { userIdOfKey } from "./keys";
import { createMMKVPersister, openQueryCacheStorage, setActivePersister } from "./persister";
import { CACHE_MAX_AGE_MS } from "./staleTimes";
import type { MMKVPersister } from "./persister";

/** A persisted cache from another app version is discarded (response shapes may differ). */
export const CACHE_BUSTER = `numo9-${Constants.expoConfig?.version ?? "0"}-1`;

export function shouldPersistQuery(query: Query): boolean {
  return (
    query.state.status === "success" &&
    userIdOfKey(query.queryKey) !== null &&
    query.meta?.persist !== false
  );
}

export interface QueryProviderProps {
  children: ReactNode;
  /** Default: the app-wide client (getQueryClient()). */
  client?: QueryClient;
  /** Persist to the encrypted MMKV cache (default true). */
  persist?: boolean;
  /** Shown while the persisted cache is opened (a few ms; the splash screen is still up). */
  fallback?: ReactNode;
}

type PersisterState = { kind: "opening" } | { kind: "none" } | { kind: "ready"; p: MMKVPersister };

export function QueryProvider({
  children,
  client = getQueryClient(),
  persist = true,
  fallback = null,
}: QueryProviderProps) {
  const [state, setState] = useState<PersisterState>(
    persist ? { kind: "opening" } : { kind: "none" },
  );

  useEffect(() => {
    startConnectivity();
  }, []);

  useEffect(() => {
    if (!persist) return;
    let active = true;
    openQueryCacheStorage()
      .then((storage) => {
        const persister = createMMKVPersister(storage);
        setActivePersister(persister);
        if (active) setState({ kind: "ready", p: persister });
      })
      .catch(() => {
        if (active) setState({ kind: "none" });
      });
    return () => {
      active = false;
    };
  }, [persist]);

  if (state.kind === "opening") return <>{fallback}</>;
  if (state.kind === "none") {
    return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
  }
  return (
    <PersistQueryClientProvider
      client={client}
      persistOptions={{
        persister: state.p,
        maxAge: CACHE_MAX_AGE_MS,
        buster: CACHE_BUSTER,
        dehydrateOptions: { shouldDehydrateQuery: shouldPersistQuery },
      }}
    >
      {children}
    </PersistQueryClientProvider>
  );
}
