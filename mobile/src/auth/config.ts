// Y-01-T16 / T18: the first-party OAuth client and the endpoints of the app's sign-in
// (backend numo9.mobile — oauth.py, auth.py, api.py).
//
// The internal OpenAPI types (src/api/schema.d.ts) do not describe these endpoints yet, so the
// auth layer calls them through its own small typed fetch wrapper (src/auth/http.ts).

/** The app's public OAuth client (django-oauth-toolkit, `numo9-mobile`, no secret). */
export const OAUTH_CLIENT_ID = "numo9-mobile";
/** The only scope of the first-party client. */
export const OAUTH_SCOPE = "mobile";

export const TOKEN_PATH = "/oauth/token/";
/** RFC 7009 revocation (django-oauth-toolkit), used only when no device was registered. */
export const REVOKE_PATH = "/oauth/revoke/";
export const DEVICES_PATH = "/api/v1/mobile/devices";

/** Refresh this long before the access token expires (clock skew, slow networks). */
export const EXPIRY_MARGIN_MS = 30_000;
/**
 * A refresh asked for within this time of the previous one returns that token instead: two
 * refreshes in a row would send an already-rotated refresh token, and the backend answers a
 * reused refresh token by revoking the whole sign-in.
 */
export const REFRESH_REUSE_WINDOW_MS = 5_000;
