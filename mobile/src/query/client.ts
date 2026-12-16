// Y-01-T22: the app's QueryClient.
import { QueryCache, QueryClient } from "@tanstack/react-query";

import { ApiError, RetryableError } from "@/api";
import { checkConnection } from "@/net/connectivity";

import { CACHE_MAX_AGE_MS, STALE_TIMES } from "./staleTimes";

/** Retry only what may succeed later (network / 5xx), twice; never a 4xx. */
export function shouldRetryQuery(failureCount: number, error: unknown): boolean {
  if (error instanceof RetryableError) return failureCount < 2;
  return !(error instanceof ApiError) && failureCount < 1;
}

export function createAppQueryClient(): QueryClient {
  return new QueryClient({
    queryCache: new QueryCache({
      // A request failed without a response: ask NetInfo, which shows the offline screen if the
      // connection is really gone (ADR-0024: "or requests fail with a network error").
      onError: (error) => {
        if (error instanceof RetryableError && error.status === 0) void checkConnection();
      },
    }),
    defaultOptions: {
      queries: {
        staleTime: STALE_TIMES.detail,
        gcTime: CACHE_MAX_AGE_MS,
        retry: shouldRetryQuery,
      },
      // Writes are never retried blindly: the send queue owns retries with idempotency keys.
      mutations: { retry: false },
    },
  });
}

let appClient: QueryClient | null = null;

/** The app-wide client (created on first use). */
export function getQueryClient(): QueryClient {
  appClient ??= createAppQueryClient();
  return appClient;
}
