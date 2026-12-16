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
import { errorFromResponse } from "./errors";
import { REQUEST_ID_HEADER } from "./headers";
import { createTransport, type TransportOptions } from "./transport";
import type { paths } from "./types";

export type ApiClient = Client<paths>;

export interface ApiClientOptions extends Partial<
  Pick<
    TransportOptions,
    | "fetch"
    | "newIdempotencyKey"
    | "newRequestId"
    | "rateLimitRetries"
    | "maxRetryWaitMs"
    | "backoffBaseMs"
    | "sleep"
  >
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
  const { tokens, activeOrg, baseUrl, clientHeader, ...transportOptions } = options;
  const transport = createTransport({
    ...withoutUndefined(transportOptions),
    tokens,
    activeOrg: activeOrg ?? (() => null),
    clientHeader: clientHeader ?? clientHeaderValue(),
  });
  return createClient<paths>({
    baseUrl: baseUrl ?? resolveApiBaseUrl(),
    fetch: transport,
  });
}

function withoutUndefined<T extends object>(value: T): Partial<T> {
  return Object.fromEntries(
    Object.entries(value).filter(([, entry]) => entry !== undefined),
  ) as Partial<T>;
}

interface FetchResult {
  data?: unknown;
  error?: unknown;
  response: Response;
}

/** The success data of an openapi-fetch result (`undefined` for 204 / empty responses). */
export type DataOf<R extends FetchResult> = [Exclude<R["data"], undefined>] extends [never]
  ? undefined
  : Exclude<R["data"], undefined>;

/**
 * Y-01-T13: the data of a call, or a typed error thrown (src/api/errors.ts):
 *
 *   const me = await unwrap(api.GET("/api/v1/me"));      // Me, or throws ApiError subclass
 *
 * Network failures already reject with RetryableError (status 0) from the transport.
 */
export async function unwrap<R extends FetchResult>(call: Promise<R>): Promise<DataOf<R>> {
  const result = await call;
  if (!result.response.ok) {
    throw errorFromResponse(
      result.response,
      result.error,
      result.response.headers.get(REQUEST_ID_HEADER),
    );
  }
  return result.data as DataOf<R>;
}
