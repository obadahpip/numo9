// Y-01-T13: the shared MSW server for Jest (started by src/test/setup/10-msw.ts).
//
//   import { server, http, HttpResponse, apiUrl } from "@/test/msw";
//   server.use(http.get(apiUrl("/api/v1/me"), () => HttpResponse.json({ ... })));
//
// Handlers added with `server.use` are reset after each test.
import { setupServer } from "msw/node";

export { delay, http, HttpResponse } from "msw";

/** Base URL the test API client uses (createTestApiClient in src/test/api.ts). */
export const TEST_API_BASE_URL = "https://api.numo9.test";

/** Absolute URL of an API path on the test base URL. */
export function apiUrl(path: string): string {
  return `${TEST_API_BASE_URL}${path}`;
}

export const server = setupServer();
