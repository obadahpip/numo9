// Y-01-T12: the fetch function behind the typed client — adds the headers every call needs.
// Y-01-T13: and the retries that belong below the screens:
//   401 → one TokenProvider.refresh() (shared by concurrent 401s) and one retry with the new
//         token; refresh failed or still 401 → TokenProvider.onAuthFailure(), the 401 goes up
//         (unwrap() turns it into UnauthenticatedError);
//   429 → wait Retry-After (or exponential backoff) and retry, at most `rateLimitRetries` times
//         and only when the wait is ≤ `maxRetryWaitMs` (else RateLimitedError reaches the caller);
//   network failure → RetryableError (status 0) with the request id as its reference.
// 5xx are NOT retried here: a write may have happened; the caller or the write queue decides.
import * as Crypto from "expo-crypto";

import type { ActiveOrgGetter, TokenProvider } from "./contracts";
import { networkError, parseRetryAfter } from "./errors";
import { CLIENT_HEADER, IDEMPOTENCY_HEADER, ORG_HEADER, REQUEST_ID_HEADER } from "./headers";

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
  /** 429 retries before the error reaches the caller (default 2). */
  rateLimitRetries: number;
  /** Longest wait the client accepts for one 429 retry (default 30 s). */
  maxRetryWaitMs: number;
  /** Backoff when a 429 has no Retry-After: base × 2^attempt (default 1 s). */
  backoffBaseMs: number;
  sleep: (ms: number) => Promise<void>;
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
  // Y-02-T33: a caller that names the organisation itself (a queued upload of the organisation
  // it was captured in, sent after the person switched) keeps it when the URL names none.
  const explicit = inPath === null ? headers.get(ORG_HEADER) : null;
  if (explicit) headers.set(ORG_HEADER, explicit);
  else if (active && (inPath === null || inPath === active)) headers.set(ORG_HEADER, active);
  else headers.delete(ORG_HEADER);
}

export function createTransport(
  options: Pick<TransportOptions, "tokens" | "activeOrg" | "clientHeader"> &
    Partial<TransportOptions>,
): (request: Request) => Promise<Response> {
  const o: TransportOptions = {
    fetch: (request) => globalThis.fetch(request),
    newIdempotencyKey: () => Crypto.randomUUID(),
    newRequestId,
    rateLimitRetries: 2,
    maxRetryWaitMs: 30_000,
    backoffBaseMs: 1_000,
    sleep: (ms) => new Promise((resolve) => setTimeout(resolve, ms)),
    ...options,
  };
  let refreshing: Promise<string | null> | null = null;
  const refreshOnce = () => {
    refreshing ??= o.tokens
      .refresh()
      .catch(() => null)
      .finally(() => {
        refreshing = null;
      });
    return refreshing;
  };

  const send = async (request: Request): Promise<Response> => {
    try {
      return await o.fetch(request);
    } catch (cause) {
      if (cause instanceof Error && cause.name === "AbortError") throw cause;
      throw networkError(cause, request.headers.get(REQUEST_ID_HEADER));
    }
  };

  return async (original) => {
    const token = await o.tokens.getAccessToken();
    prepare(original, o, token);
    // A pristine copy for each retry (a body can be read once).
    const template = original.clone();
    let response = await send(original);

    if (response.status === 401 && token !== null) {
      const fresh = await refreshOnce();
      if (fresh !== null) {
        const retry = template.clone();
        prepare(retry, o, fresh);
        response = await send(retry);
      }
      if (response.status === 401) o.tokens.onAuthFailure();
    }

    for (let attempt = 0; response.status === 429 && attempt < o.rateLimitRetries; attempt++) {
      const wait =
        parseRetryAfter(response.headers.get("Retry-After")) ?? o.backoffBaseMs * 2 ** attempt;
      if (wait > o.maxRetryWaitMs) break;
      await o.sleep(wait);
      const retry = template.clone();
      prepare(retry, o, await o.tokens.getAccessToken());
      response = await send(retry);
    }
    return withReference(response, original.headers.get(REQUEST_ID_HEADER));
  };
}

/**
 * A failed response always names its support reference: the backend echoes X-Request-ID, and a
 * proxy error page (502 from the load balancer) gets the id the request was sent with.
 */
function withReference(response: Response, requestId: string | null): Response {
  if (response.ok || requestId === null || response.headers.has(REQUEST_ID_HEADER)) {
    return response;
  }
  const headers = new Headers(response.headers);
  headers.set(REQUEST_ID_HEADER, requestId);
  return new Response(response.body, {
    status: response.status,
    statusText: response.statusText,
    headers,
  });
}
