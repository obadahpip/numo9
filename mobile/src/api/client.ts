// Y-01-T12: typed client for the internal API (/api/v1/*), generated types + openapi-fetch.
//
//   const api = createApiClient({ tokens, activeOrg });
//   const { data } = await api.GET("/api/v1/me");
//   await api.POST("/api/v1/o/{org}/invoices", { params: { path: { org } }, body });
//
// Every request gets (src/api/transport.ts):
//   Authorization: Bearer <token>   from the TokenProvider (none when signed out)
//   X-Numo9-Org: <uuid>             the active organisation (the backend's header, A-01-T03)
//   X-Request-ID: mob-<16 hex>      support reference, echoed by the backend (A-04-T04)
//   X-Client: numo9-mobile/<version> (<platform>)
//   Idempotency-Key: <uuid>         on POST/PUT/PATCH/DELETE (kept when the caller set one)
import createClient, { type Client } from "openapi-fetch";

import { clientHeaderValue, resolveApiBaseUrl } from "./config";
import type { ActiveOrgGetter, TokenProvider } from "./contracts";
import { createTransport, type TransportOptions } from "./transport";
import type { paths } from "./types";

export type ApiClient = Client<paths>;

export interface ApiClientOptions extends Partial<
  Pick<TransportOptions, "fetch" | "newIdempotencyKey" | "newRequestId">
> {
  tokens: TokenProvider;
  /** Active organisation (X-Numo9-Org); omit for screens without one. */
  activeOrg?: ActiveOrgGetter;
  /** Defaults to resolveApiBaseUrl() (EXPO_PUBLIC_API_BASE_URL → app config → variant). */
  baseUrl?: string;
  /** Defaults to clientHeaderValue(). */
  clientHeader?: string;
}

export function createApiClient(options: ApiClientOptions): ApiClient {
  const transport = createTransport({
    tokens: options.tokens,
    activeOrg: options.activeOrg ?? (() => null),
    clientHeader: options.clientHeader ?? clientHeaderValue(),
    ...(options.fetch ? { fetch: options.fetch } : {}),
    ...(options.newIdempotencyKey ? { newIdempotencyKey: options.newIdempotencyKey } : {}),
    ...(options.newRequestId ? { newRequestId: options.newRequestId } : {}),
  });
  return createClient<paths>({
    baseUrl: options.baseUrl ?? resolveApiBaseUrl(),
    fetch: transport,
  });
}
