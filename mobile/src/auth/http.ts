// Y-01-T16 / T18: a small typed fetch wrapper for the sign-in endpoints that the generated API
// types do not describe yet (the schema is regenerated at integration; nothing here depends on
// it):
//
//   POST   /oauth/token/                     password and refresh_token grants (form-encoded)
//   POST   /oauth/revoke/                    revoke a refresh token (RFC 7009)
//   POST   /api/v1/mobile/devices            register this installation (bearer)
//   DELETE /api/v1/mobile/devices/{id}       sign this device out — its tokens are revoked
//
// Every call sends X-Client, X-Request-ID (support reference) and Accept-Language (the backend
// translates error_description into the person's language).
import { CLIENT_HEADER, newRequestId, REQUEST_ID_HEADER, RetryableError } from "@/api";
import type { MobileLocale } from "@/i18n";

import { DEVICES_PATH, OAUTH_CLIENT_ID, OAUTH_SCOPE, REVOKE_PATH, TOKEN_PATH } from "./config";
import { AuthError, authErrorFromResponse } from "./errors";

/** A successful token response (RFC 6749 §5.1). */
export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  /** Seconds (3600 for the app's access tokens). */
  expires_in: number;
  scope?: string;
}

export interface PasswordGrant {
  email: string;
  password: string;
  /** TOTP code or an unused recovery code. */
  otp?: string;
}

/** Body of POST /api/v1/mobile/devices (numo9.mobile.api.DeviceRegisterSerializer). */
export interface DeviceRegistration {
  device_id: string;
  platform: "ios" | "android";
  model?: string;
  os_version?: string;
  app_version: string;
  /** Expo push token; null or "" removes it, absent keeps the current one. */
  push_token?: string | null;
}

/** A device as the backend returns it (numo9.mobile.api.DeviceSerializer). */
export interface RegisteredDevice {
  id: string;
  device_id: string;
  name: string;
  platform: "ios" | "android";
  model: string;
  os_version: string;
  app_version: string;
  push_enabled: boolean;
  is_current: boolean;
  last_seen_at: string;
  created_at: string;
}

export interface AuthHttp {
  passwordGrant(grant: PasswordGrant): Promise<TokenResponse>;
  refreshGrant(refreshToken: string): Promise<TokenResponse>;
  revokeRefreshToken(refreshToken: string): Promise<void>;
  registerDevice(accessToken: string, body: DeviceRegistration): Promise<RegisteredDevice>;
  revokeDevice(accessToken: string, deviceId: string): Promise<void>;
}

export interface AuthHttpOptions {
  baseUrl: string;
  clientHeader: string;
  /** The app's current language (Accept-Language). */
  locale: () => MobileLocale;
  fetch?: (request: Request) => Promise<Response>;
}

function isTokenResponse(value: unknown): value is TokenResponse {
  if (typeof value !== "object" || value === null) return false;
  const v = value as Record<string, unknown>;
  return (
    typeof v.access_token === "string" &&
    typeof v.refresh_token === "string" &&
    typeof v.expires_in === "number"
  );
}

async function json(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

export function createAuthHttp(options: AuthHttpOptions): AuthHttp {
  const doFetch = options.fetch ?? ((request: Request) => globalThis.fetch(request));
  const base = options.baseUrl.replace(/\/+$/, "");

  const send = async (
    path: string,
    init: RequestInit,
  ): Promise<{ response: Response; ref: string }> => {
    const ref = newRequestId();
    const headers = new Headers(init.headers);
    headers.set(CLIENT_HEADER, options.clientHeader);
    headers.set(REQUEST_ID_HEADER, ref);
    headers.set("Accept", "application/json");
    headers.set("Accept-Language", options.locale());
    try {
      const response = await doFetch(new Request(`${base}${path}`, { ...init, headers }));
      return { response, ref: response.headers.get(REQUEST_ID_HEADER) ?? ref };
    } catch (cause) {
      throw new AuthError({
        kind: "offline",
        status: 0,
        reference: ref,
        description: String(cause),
      });
    }
  };

  const token = async (params: Record<string, string>): Promise<TokenResponse> => {
    const { response, ref } = await send(TOKEN_PATH, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams(params).toString(),
    });
    const body = await json(response);
    if (response.ok && isTokenResponse(body)) return body;
    if (response.ok)
      throw new AuthError({ kind: "server", status: response.status, reference: ref });
    throw authErrorFromResponse(response.status, body, response.headers, ref);
  };

  const bearer = (accessToken: string) => ({ Authorization: `Bearer ${accessToken}` });

  return {
    passwordGrant: ({ email, password, otp }) =>
      token({
        grant_type: "password",
        client_id: OAUTH_CLIENT_ID,
        scope: OAUTH_SCOPE,
        username: email.trim(),
        password,
        ...(otp ? { otp: otp.replace(/\s+/g, "") } : {}),
      }),

    refreshGrant: (refreshToken) =>
      token({
        grant_type: "refresh_token",
        client_id: OAUTH_CLIENT_ID,
        refresh_token: refreshToken,
      }),

    revokeRefreshToken: async (refreshToken) => {
      await send(REVOKE_PATH, {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: new URLSearchParams({
          token: refreshToken,
          token_type_hint: "refresh_token",
          client_id: OAUTH_CLIENT_ID,
        }).toString(),
      });
    },

    registerDevice: async (accessToken, payload) => {
      const { response, ref } = await send(DEVICES_PATH, {
        method: "POST",
        headers: { ...bearer(accessToken), "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const body = await json(response);
      if (!response.ok || typeof body !== "object" || body === null) {
        throw new RetryableError({
          status: response.status,
          code: null,
          message: `device registration failed (${response.status})`,
          reference: ref,
          body,
        });
      }
      return body as RegisteredDevice;
    },

    revokeDevice: async (accessToken, deviceId) => {
      const { response } = await send(`${DEVICES_PATH}/${encodeURIComponent(deviceId)}`, {
        method: "DELETE",
        headers: bearer(accessToken),
      });
      // 404: already signed out (from the web's session list) — the same outcome.
      if (!response.ok && response.status !== 404 && response.status !== 401) {
        throw new AuthError({ kind: "server", status: response.status });
      }
    },
  };
}
