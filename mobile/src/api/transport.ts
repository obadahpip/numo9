// Y-01-T12: the fetch function behind the typed client — adds the headers every call needs.
import * as Crypto from "expo-crypto";

import type { ActiveOrgGetter, TokenProvider } from "./contracts";

/** The backend's active-organisation header (numo9.tenancy.middleware, A-01-T03). */
export const ORG_HEADER = "X-Numo9-Org";
/** Support reference: sent by the client, echoed by the API (numo9.audit.context, A-04-T04). */
export const REQUEST_ID_HEADER = "X-Request-ID";
export const CLIENT_HEADER = "X-Client";
export const IDEMPOTENCY_HEADER = "Idempotency-Key";

const WRITE_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);
/** `/api/v1/o/<org>/…`: the organisation named by the URL (same pattern as the backend). */
const ORG_PATH = /^\/(?:api\/v\d+\/)?o\/([^/]+)(?:\/|$)/;

export interface TransportOptions {
  tokens: TokenProvider;
  activeOrg: ActiveOrgGetter;
  clientHeader: string;
  fetch: (request: Request) => Promise<Response>;
  newIdempotencyKey: () => string;
  newRequestId: () => string;
}

/** A new `X-Request-ID` (8–64 of `A–Z a–z 0–9 . _ -`), like the web's `web-…` references. */
export function newRequestId(): string {
  return `mob-${Crypto.randomUUID().replaceAll("-", "").slice(0, 16)}`;
}

/** The organisation id in the URL path, if the endpoint is organisation-scoped. */
export function orgInPath(url: string): string | null {
  const match = ORG_PATH.exec(new URL(url).pathname);
  return match?.[1] ? decodeURIComponent(match[1]) : null;
}

/** Headers for one attempt (the token can change between attempts after a refresh). */
export function prepare(request: Request, options: TransportOptions, token: string | null) {
  const headers = request.headers;
  if (token) headers.set("Authorization", `Bearer ${token}`);
  else headers.delete("Authorization");
  headers.set(CLIENT_HEADER, options.clientHeader);
  if (!headers.has(REQUEST_ID_HEADER)) headers.set(REQUEST_ID_HEADER, options.newRequestId());
  if (WRITE_METHODS.has(request.method.toUpperCase()) && !headers.has(IDEMPOTENCY_HEADER)) {
    headers.set(IDEMPOTENCY_HEADER, options.newIdempotencyKey());
  }
  // The backend answers 400 when the URL and the header name different organisations: the URL
  // wins, so the header is only added when it agrees (or the URL names none).
  const active = options.activeOrg();
  const inPath = orgInPath(request.url);
  if (active && (inPath === null || inPath === active)) headers.set(ORG_HEADER, active);
  else headers.delete(ORG_HEADER);
}

export function createTransport(
  options: Pick<TransportOptions, "tokens" | "activeOrg" | "clientHeader"> &
    Partial<TransportOptions>,
): (request: Request) => Promise<Response> {
  const resolved: TransportOptions = {
    fetch: (request) => globalThis.fetch(request),
    newIdempotencyKey: () => Crypto.randomUUID(),
    newRequestId,
    ...options,
  };
  return async (request) => {
    prepare(request, resolved, await resolved.tokens.getAccessToken());
    return resolved.fetch(request);
  };
}
