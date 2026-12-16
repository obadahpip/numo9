// Y-01-T12: an API client for tests, pointed at the MSW base URL (src/test/msw.ts).
import { createApiClient, type ApiClientOptions, type TokenProvider } from "@/api";

import { TEST_API_BASE_URL } from "./msw";

/** A TokenProvider whose methods are jest mocks: `token` now, `refreshed` after refresh(). */
export function fakeTokens(
  token: string | null = "access-1",
  refreshed: string | null = "access-2",
) {
  let current = token;
  const tokens = {
    getAccessToken: jest.fn(async () => current),
    refresh: jest.fn(async () => {
      current = refreshed;
      return refreshed;
    }),
    onAuthFailure: jest.fn(() => undefined),
  } satisfies TokenProvider;
  return tokens;
}

export function createTestApiClient(options: Partial<ApiClientOptions> = {}) {
  return createApiClient({
    tokens: fakeTokens(),
    baseUrl: TEST_API_BASE_URL,
    clientHeader: "numo9-mobile/1.0.0 (ios 18.0)",
    ...options,
  });
}
