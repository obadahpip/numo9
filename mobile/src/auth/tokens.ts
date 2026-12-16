// Y-01-T18: the app's TokenProvider (src/api/contracts.ts) — access token in memory, refresh
// token in the keychain, refresh-token rotation, one refresh at a time.
//
// Single flight, two levels:
// - the API transport (src/api/transport.ts) already shares ONE refresh() between concurrent
//   401s of a client — reused as is;
// - this provider additionally shares one refresh between every caller of getAccessToken()
//   (an access token known to be expired is refreshed BEFORE the requests go out, so 10 parallel
//   requests cause one refresh and no 401 at all), between API clients, and between a 401 that
//   arrives just after a refresh finished: the backend rotates the refresh token on every use
//   and treats a reused one as theft (it revokes the whole sign-in), so two refreshes with the
//   same refresh token must never be sent.
//
// A refresh that fails for a transient reason (offline, 5xx) keeps the session: onAuthFailure()
// then does not sign the person out. A refused refresh token (invalid_grant) ends the session.
import type { TokenProvider } from "@/api";

import { EXPIRY_MARGIN_MS, REFRESH_REUSE_WINDOW_MS } from "./config";
import { AuthError } from "./errors";
import type { AuthHttp, TokenResponse } from "./http";
import { KEYS, type SecureStorage } from "./storage";

export interface TokenManager extends TokenProvider {
  /** Keep the tokens of a successful sign-in (refresh token → keychain, access → memory). */
  setTokens(tokens: TokenResponse): Promise<void>;
  /** The access token in memory, without refreshing (null when none or expired). */
  peekAccessToken(): string | null;
  /** A refresh token is stored (a session exists on this phone). */
  hasRefreshToken(): Promise<boolean>;
  /** The stored refresh token (for revocation at sign-out). */
  refreshToken(): Promise<string | null>;
  /** Forget the in-memory token; refreshes still in flight are discarded. */
  forget(): void;
}

export interface TokenManagerOptions {
  http: Pick<AuthHttp, "refreshGrant">;
  storage: SecureStorage;
  /** The refresh token was refused: the session is over (called once per failure). */
  onSessionEnded: () => void;
  now?: () => number;
}

interface AccessToken {
  value: string;
  expiresAt: number;
}

export function createTokenManager({
  http,
  storage,
  onSessionEnded,
  now = () => Date.now(),
}: TokenManagerOptions): TokenManager {
  let access: AccessToken | null = null;
  let lastIssuedAt = Number.NEGATIVE_INFINITY;
  let inflight: Promise<string | null> | null = null;
  /** Why the last refresh failed: transient failures must not sign the person out. */
  let lastFailure: "transient" | "refused" | null = null;
  /** Bumped by forget(): a refresh that started before a sign-out must not store its tokens. */
  let generation = 0;

  const fresh = (): string | null =>
    access !== null && access.expiresAt - EXPIRY_MARGIN_MS > now() ? access.value : null;

  const keep = (tokens: TokenResponse) => {
    access = { value: tokens.access_token, expiresAt: now() + tokens.expires_in * 1000 };
    lastIssuedAt = now();
    lastFailure = null;
  };

  const doRefresh = async (): Promise<string | null> => {
    const started = generation;
    const refreshToken = await storage.get(KEYS.refreshToken);
    if (refreshToken === null) {
      lastFailure = "refused";
      return null;
    }
    try {
      const tokens = await http.refreshGrant(refreshToken);
      if (started !== generation) return null;
      // The old refresh token is dead from now on: store the new one before anything uses it.
      await storage.set(KEYS.refreshToken, tokens.refresh_token);
      keep(tokens);
      return tokens.access_token;
    } catch (error) {
      if (started !== generation) return null;
      if (error instanceof AuthError && (error.kind === "offline" || error.kind === "server")) {
        lastFailure = "transient";
        return null;
      }
      lastFailure = "refused";
      access = null;
      onSessionEnded();
      return null;
    }
  };

  const refresh = (): Promise<string | null> => {
    if (inflight) return inflight;
    // Refreshed a moment ago (a 401 of a request sent with the previous token): use that.
    const current = fresh();
    if (current !== null && now() - lastIssuedAt < REFRESH_REUSE_WINDOW_MS) {
      return Promise.resolve(current);
    }
    inflight = doRefresh().finally(() => {
      inflight = null;
    });
    return inflight;
  };

  return {
    async getAccessToken() {
      const current = fresh();
      if (current !== null) return current;
      const renewed = await refresh();
      // Offline / 5xx: send the old token; the 401 path decides (and keeps the session).
      return renewed ?? access?.value ?? null;
    },
    refresh,
    onAuthFailure() {
      if (lastFailure === "transient") return;
      if (lastFailure === "refused") return; // onSessionEnded already ran for this failure
      // A brand-new token was refused too: the sign-in was revoked.
      access = null;
      onSessionEnded();
    },
    async setTokens(tokens) {
      generation += 1;
      await storage.set(KEYS.refreshToken, tokens.refresh_token);
      keep(tokens);
    },
    peekAccessToken: fresh,
    hasRefreshToken: async () => (await storage.get(KEYS.refreshToken)) !== null,
    refreshToken: () => storage.get(KEYS.refreshToken),
    forget() {
      generation += 1;
      access = null;
      inflight = null;
      lastFailure = null;
      lastIssuedAt = Number.NEGATIVE_INFINITY;
    },
  };
}
