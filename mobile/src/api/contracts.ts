// Y-01-T12: what the API client needs from the rest of the app, injected (no import of auth or
// state code here): the auth layer (Y-01-T16, secure storage) implements TokenProvider, the
// state layer gives the active organisation.

/** Access tokens for `Authorization: Bearer …` (OAuth2, W-01 django-oauth-toolkit). */
export interface TokenProvider {
  /** The current access token, or null when signed out (the request goes without one). */
  getAccessToken(): Promise<string | null>;
  /**
   * Get a new access token with the refresh token after a 401; null when that is impossible
   * (no refresh token, refresh refused). Called at most once per failed request, and concurrent
   * 401s share one call.
   */
  refresh(): Promise<string | null>;
  /** The session is over (refresh failed or the new token was refused too): sign the user out. */
  onAuthFailure(): void;
}

/**
 * Public id (UUID) of the active organisation, or null (no organisation chosen, practice-level
 * screens). Sent as `X-Numo9-Org`; organisation-scoped endpoints also carry it in their path
 * (`/api/v1/o/{org}/…`) — see mobile/README.md "API client".
 */
export type ActiveOrgGetter = () => string | null;

/** Signed-out provider: no token, no refresh (tests, public screens). */
export const anonymousTokens: TokenProvider = {
  getAccessToken: async () => null,
  refresh: async () => null,
  onAuthFailure: () => undefined,
};
