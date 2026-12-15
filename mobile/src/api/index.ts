// Y-01-T12 / T13: the internal API client — import from "@/api".
export { createApiClient, type ApiClient, type ApiClientOptions } from "./client";
export { clientHeaderValue, DEFAULT_API_BASE_URLS, resolveApiBaseUrl } from "./config";
export { anonymousTokens, type ActiveOrgGetter, type TokenProvider } from "./contracts";
export {
  CLIENT_HEADER,
  IDEMPOTENCY_HEADER,
  newRequestId,
  ORG_HEADER,
  REQUEST_ID_HEADER,
} from "./transport";
export type { components, operations, paths, Schema } from "./types";
