// Y-01-T16 / T17: what the token endpoint refused, as one typed error.
//
// The backend answers OAuth error responses with Numo9's stable `code` and a translated
// `error_description` (numo9.mobile.oauth):
//   400 {"error": "invalid_grant", "code": "auth.invalid_credentials", "error_description": …}
//   429 {"error": "invalid_grant", "code": "auth.account_locked", "retry_after": 900} + Retry-After
import { parseRetryAfter } from "@/api";

export type AuthErrorKind =
  /** Wrong email or password (also: inactive account — the backend does not say which). */
  | "invalid_credentials"
  /** Verified email required; the backend has just sent a new link. */
  | "email_unverified"
  /** The person uses an authenticator app: send `otp`. */
  | "mfa_required"
  /** The TOTP / recovery code was wrong (counted towards the lockout). */
  | "mfa_invalid"
  /** Too many failures: locked for `retryAfterSeconds`. */
  | "locked"
  /** Several failures: the web's security check (CAPTCHA) is required — not available in the app. */
  | "captcha_required"
  /** The refresh token is no longer valid (rotated, revoked, signed out elsewhere). */
  | "session_ended"
  /** No connection (or the server could not be reached). */
  | "offline"
  /** 5xx or an answer the app does not understand. */
  | "server";

const KINDS_BY_CODE: Record<string, AuthErrorKind> = {
  "auth.invalid_credentials": "invalid_credentials",
  "auth.email_unverified": "email_unverified",
  "auth.mfa_required": "mfa_required",
  "auth.mfa_invalid": "mfa_invalid",
  "auth.account_locked": "locked",
  "auth.captcha_required": "captcha_required",
};

export class AuthError extends Error {
  readonly kind: AuthErrorKind;
  readonly status: number;
  /** Numo9's code (`auth.mfa_invalid`), or the OAuth `error` when there is none. */
  readonly code: string | null;
  /** The backend's translated text (fallback when the app has no text of its own). */
  readonly description: string | null;
  /** Locked: seconds until the next attempt (Retry-After / `retry_after`). */
  readonly retryAfterSeconds: number | null;
  /** Attempts left before a lockout, when the backend says (it does not today). */
  readonly remainingAttempts: number | null;
  /** The X-Request-ID, the support reference. */
  readonly reference: string | null;

  constructor(init: {
    kind: AuthErrorKind;
    status: number;
    code?: string | null;
    description?: string | null;
    retryAfterSeconds?: number | null;
    remainingAttempts?: number | null;
    reference?: string | null;
  }) {
    super(init.description ?? init.code ?? init.kind);
    this.name = "AuthError";
    this.kind = init.kind;
    this.status = init.status;
    this.code = init.code ?? null;
    this.description = init.description ?? null;
    this.retryAfterSeconds = init.retryAfterSeconds ?? null;
    this.remainingAttempts = init.remainingAttempts ?? null;
    this.reference = init.reference ?? null;
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function positiveInt(value: unknown): number | null {
  const n = typeof value === "string" ? Number(value) : value;
  return typeof n === "number" && Number.isFinite(n) && n >= 0 ? Math.ceil(n) : null;
}

/** The AuthError for a refused token-endpoint response. */
export function authErrorFromResponse(
  status: number,
  body: unknown,
  headers: Headers,
  reference: string | null,
): AuthError {
  const data = isRecord(body) ? body : {};
  const code = typeof data.code === "string" ? data.code : null;
  const oauthError = typeof data.error === "string" ? data.error : null;
  const description = typeof data.error_description === "string" ? data.error_description : null;
  const retryAfterMs = parseRetryAfter(headers.get("Retry-After"));
  const retryAfterSeconds =
    positiveInt(data.retry_after) ??
    (retryAfterMs !== null ? Math.ceil(retryAfterMs / 1000) : null);
  const remainingAttempts = positiveInt(data.remaining_attempts);

  let kind: AuthErrorKind;
  if (code !== null && KINDS_BY_CODE[code]) kind = KINDS_BY_CODE[code];
  else if (status === 429) kind = "locked";
  else if (status >= 500) kind = "server";
  else if (oauthError === "invalid_grant" || oauthError === "invalid_client") {
    kind = "session_ended";
  } else kind = "server";
  return new AuthError({
    kind,
    status,
    code: code ?? oauthError,
    description,
    retryAfterSeconds,
    remainingAttempts,
    reference,
  });
}

/** Whole minutes to wait (at least 1), for "try again in 15 minutes". */
export function minutesToWait(seconds: number | null): number {
  return Math.max(1, Math.ceil((seconds ?? 60) / 60));
}
