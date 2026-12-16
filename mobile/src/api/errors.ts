// Y-01-T13: every failed API call becomes one typed error.
//
// Backend error bodies (numo9.i18n.exceptions, A-10-T14):
//   request-level   {"detail": "<message in the user's language>", "code": "not_found", ...extra}
//   field errors    DRF's {"field": ["message"], "lines": [{"amount": ["message"]}],
//                   "non_field_errors": ["message"]}
//   402             {"code": "entitlement.feature_not_in_package", "feature", "product",
//                   "product_name", "packages": [{code, name}]}       (numo9.catalogue.drf)
//                   {"code": "entitlement.organisation_read_only", "reason", "since"}
//                   (numo9.entitlements.drf)
//   403             {"code": "permission.denied", "detail", "explain": {...}}  (numo9.rbac.drf)
//   409             {"code": "sales.invoice.stale", "detail", "version": 7, ...}
//   429             {"code": "request.rate_limited", ...} + Retry-After (numo9.scale.ratelimit)
// Every error carries `reference`: the X-Request-ID the backend echoed (or the one we sent).
import { REQUEST_ID_HEADER } from "./headers";

type Body = Record<string, unknown>;

export interface ApiErrorInit {
  status: number;
  code: string | null;
  message: string;
  reference: string | null;
  body: unknown;
}

/** Base class: anything the API (or the network) refused. */
export class ApiError extends Error {
  readonly status: number;
  /** The backend's stable error code (`permission.denied`, …), when it sent one. */
  readonly code: string | null;
  /** Support reference shown to the user ("Reference mob-3f2a…"): the request id. */
  readonly reference: string | null;
  readonly body: unknown;

  constructor(init: ApiErrorInit) {
    super(init.message);
    this.name = new.target.name;
    this.status = init.status;
    this.code = init.code;
    this.reference = init.reference;
    this.body = init.body;
  }
}

/** 400: field errors for the form (`lines.0.amount` paths) and errors of the whole form. */
export class ValidationError extends ApiError {
  readonly fieldErrors: Readonly<Record<string, readonly string[]>>;
  readonly formErrors: readonly string[];

  constructor(init: ApiErrorInit, fieldErrors: Record<string, string[]>, formErrors: string[]) {
    super(init);
    this.fieldErrors = fieldErrors;
    this.formErrors = formErrors;
  }
}

/** 401 after the one refresh attempt: the session is over (TokenProvider.onAuthFailure ran). */
export class UnauthenticatedError extends ApiError {}

export interface GatedPackage {
  code: string;
  name: string;
}

/**
 * 402: the organisation's package does not include the feature (`kind: "feature"`, naming the
 * product and the packages that include it), or the organisation is read-only (`kind:
 * "read_only"`: unpaid, trial ended, cancelled).
 */
export class GatedError extends ApiError {
  readonly kind: "feature" | "read_only";
  readonly product: string | null;
  readonly productName: string | null;
  readonly feature: string | null;
  readonly packages: readonly GatedPackage[];
  /** read_only: why (`payment_failed`, …) and since when (ISO date-time). */
  readonly readOnlyReason: string | null;
  readonly since: string | null;

  constructor(init: ApiErrorInit, body: Body) {
    super(init);
    this.kind = init.code === "entitlement.organisation_read_only" ? "read_only" : "feature";
    this.product = text(body.product);
    this.productName = text(body.product_name);
    this.feature = text(body.feature);
    this.packages = Array.isArray(body.packages)
      ? body.packages.filter(isRecord).map((p) => ({
          code: text(p.code) ?? "",
          name: text(p.name) ?? "",
        }))
      : [];
    this.readOnlyReason = text(body.reason);
    this.since = text(body.since);
  }
}

/** 403: not allowed. `reason` is the backend code; `explain` the "why can't I?" payload. */
export class PermissionError extends ApiError {
  readonly reason: string;
  readonly explain: unknown;

  constructor(init: ApiErrorInit, body: Body) {
    super(init);
    this.reason = init.code ?? "permission.denied";
    this.explain = body.explain ?? null;
  }
}

/** 404: gone, never existed, or another organisation's (the backend does not say which). */
export class NotFoundError extends ApiError {}

/** 409: someone else changed it. `latest` is what the server sent besides detail and code. */
export class ConflictError extends ApiError {
  readonly latest: Readonly<Body>;
  readonly etag: string | null;

  constructor(init: ApiErrorInit, body: Body, etag: string | null) {
    super(init);
    const { detail: _detail, code: _code, ...latest } = body;
    this.latest = latest;
    this.etag = etag;
  }
}

/** Try again later: 5xx, network failure (`status` 0), 429 (RateLimitedError). */
export class RetryableError extends ApiError {
  /** How long to wait before trying again, when the server said (Retry-After). */
  readonly retryAfterMs: number | null;

  constructor(init: ApiErrorInit, retryAfterMs: number | null = null) {
    super(init);
    this.retryAfterMs = retryAfterMs;
  }
}

/** 429 that is still refused after the client's own backoff retries. */
export class RateLimitedError extends RetryableError {}

function isRecord(value: unknown): value is Body {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function text(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

/** Retry-After as milliseconds: delta-seconds or an HTTP date; null when absent or invalid. */
export function parseRetryAfter(value: string | null, now: number = Date.now()): number | null {
  if (value === null || value.trim() === "") return null;
  const trimmed = value.trim();
  if (/^\d+$/.test(trimmed)) return Number(trimmed) * 1000;
  const date = Date.parse(trimmed);
  return Number.isNaN(date) ? null : Math.max(0, date - now);
}

/** Flatten DRF field errors: {"lines": [{"amount": ["x"]}]} → {"lines.0.amount": ["x"]}. */
export function flattenFieldErrors(body: Body): {
  fieldErrors: Record<string, string[]>;
  formErrors: string[];
} {
  const fieldErrors: Record<string, string[]> = {};
  const formErrors: string[] = [];
  const visit = (value: unknown, path: string) => {
    if (typeof value === "string") {
      if (path === "" || path === "non_field_errors" || path === "detail") formErrors.push(value);
      else (fieldErrors[path] ??= []).push(value);
      return;
    }
    if (Array.isArray(value)) {
      const strings = value.every((item) => typeof item === "string");
      value.forEach((item, index) => visit(item, strings ? path : join(path, String(index))));
      return;
    }
    if (isRecord(value)) {
      for (const [key, nested] of Object.entries(value)) visit(nested, join(path, key));
    }
  };
  for (const [key, value] of Object.entries(body)) {
    if (key === "code") continue;
    visit(value, key);
  }
  return { fieldErrors, formErrors };
}

function join(path: string, key: string): string {
  return path === "" ? key : `${path}.${key}`;
}

function messageOf(body: unknown, status: number): string {
  if (isRecord(body) && typeof body.detail === "string") return body.detail;
  if (typeof body === "string" && body.trim() !== "" && body.length < 300) return body;
  return `HTTP ${status}`;
}

/** The typed error for a failed response; `body` is the parsed JSON (or text) of the response. */
export function errorFromResponse(
  response: Response,
  body: unknown,
  sentRequestId: string | null = null,
): ApiError {
  const status = response.status;
  const record = isRecord(body) ? body : {};
  const init: ApiErrorInit = {
    status,
    code: text(record.code),
    message: messageOf(body, status),
    reference: response.headers.get(REQUEST_ID_HEADER) ?? sentRequestId,
    body,
  };
  if (status === 400) {
    const { fieldErrors, formErrors } = flattenFieldErrors(record);
    if (formErrors.length === 0 && Object.keys(fieldErrors).length === 0) {
      formErrors.push(init.message);
    }
    return new ValidationError(init, fieldErrors, formErrors);
  }
  if (status === 401) return new UnauthenticatedError(init);
  if (status === 402) return new GatedError(init, record);
  if (status === 403) return new PermissionError(init, record);
  if (status === 404) return new NotFoundError(init);
  if (status === 409) return new ConflictError(init, record, response.headers.get("ETag"));
  if (status === 429) {
    return new RateLimitedError(init, parseRetryAfter(response.headers.get("Retry-After")));
  }
  if (status >= 500) {
    return new RetryableError(init, parseRetryAfter(response.headers.get("Retry-After")));
  }
  return new ApiError(init);
}

/** A request that never got a response (offline, DNS, TLS, timeout). */
export function networkError(cause: unknown, requestId: string | null): RetryableError {
  const error = new RetryableError({
    status: 0,
    code: "network",
    message: cause instanceof Error ? cause.message : "Network request failed",
    reference: requestId,
    body: null,
  });
  (error as { cause?: unknown }).cause = cause;
  return error;
}
