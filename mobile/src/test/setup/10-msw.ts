// Y-01-T13: MSW for every test file. Node's fetch classes replace the expo/fetch stub (see
// src/test/environment.js), then one MSW server (src/test/msw.ts) listens for the whole file.
// A request no handler answers fails the test: add handlers per test with `server.use(...)`.
import { server } from "../msw";

type FetchGlobals = Record<string, unknown>;
const nodeFetch = (globalThis as { __NODE_FETCH__?: FetchGlobals }).__NODE_FETCH__;
if (nodeFetch) {
  for (const [name, value] of Object.entries(nodeFetch)) {
    if (value !== undefined) {
      Object.defineProperty(globalThis, name, {
        value,
        configurable: true,
        writable: true,
        enumerable: true,
      });
    }
  }
}

beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());
