// Y-01-T16…T19: auth test helpers — a session on memory storage, a scriptable biometric sensor
// and MSW handlers for the sign-in endpoints.
//
//   const { session, storage, biometrics } = createTestSession();
//   server.use(tokenEndpoint((params) => tokens()));
import {
  createSession,
  memoryStorage,
  type BiometricEnvironment,
  type BiometricFailure,
  type Biometrics,
  type SessionOptions,
} from "@/auth";

import { apiUrl, http, HttpResponse, TEST_API_BASE_URL } from "./msw";

export interface FakeBiometrics extends Biometrics {
  env: BiometricEnvironment;
  /** Next prompt result (marker read / confirmations). */
  outcome: "ok" | BiometricFailure;
  /** Simulate a new fingerprint: the keychain item becomes unreadable. */
  invalidate(): void;
  marker: string | null;
  prompts: string[];
}

export function fakeBiometrics(env: Partial<BiometricEnvironment> = {}): FakeBiometrics {
  const fake: FakeBiometrics = {
    env: { hasHardware: true, isEnrolled: true, level: 3, types: [2], ...env },
    outcome: "ok",
    marker: null,
    prompts: [],
    invalidate() {
      fake.marker = null;
    },
    environment: async () => ({ ...fake.env, types: [...fake.env.types] }),
    async writeMarker(marker, prompt) {
      fake.prompts.push(prompt);
      if (fake.outcome !== "ok") return { ok: false, error: fake.outcome };
      fake.marker = marker;
      return { ok: true };
    },
    async readMarker(prompt) {
      fake.prompts.push(prompt);
      if (fake.outcome !== "ok") return { ok: false, error: fake.outcome };
      return { ok: true, value: fake.marker };
    },
    async deleteMarker() {
      fake.marker = null;
    },
    async confirmWithDevicePasscode(prompt) {
      fake.prompts.push(prompt);
      return { ok: true };
    },
    async confirm(prompt) {
      fake.prompts.push(prompt);
      return fake.outcome === "ok" ? { ok: true } : { ok: false, error: fake.outcome };
    },
  };
  return fake;
}

export function createTestSession(
  options: SessionOptions & { initial?: Record<string, string> } = {},
) {
  const { initial, ...rest } = options;
  const storage = memoryStorage(initial);
  const biometrics = (rest.biometrics as FakeBiometrics | undefined) ?? fakeBiometrics();
  const session = createSession({
    storage,
    biometrics,
    baseUrl: TEST_API_BASE_URL,
    clientHeader: "numo9-mobile/1.0.0 (ios 18.0)",
    ...rest,
  });
  return { session, storage, biometrics };
}

let issued = 0;

/** A token response like the backend's (fresh tokens each call). */
export function tokenResponse(expiresIn = 3600) {
  issued += 1;
  return {
    access_token: `access-${issued}`,
    refresh_token: `refresh-${issued}`,
    token_type: "Bearer",
    expires_in: expiresIn,
    scope: "mobile",
  };
}

/** An OAuth error like numo9.mobile.oauth's. */
export function oauthError(code: string, description: string, status = 400, retryAfter?: number) {
  return HttpResponse.json(
    {
      error: "invalid_grant",
      code,
      error_description: description,
      ...(retryAfter ? { retry_after: retryAfter } : {}),
    },
    { status, headers: retryAfter ? { "Retry-After": String(retryAfter) } : {} },
  );
}

type Params = Record<string, string>;

/** POST /oauth/token/ with the form fields parsed; `respond` returns the response. */
export function tokenEndpoint(
  respond: (params: Params, request: Request) => Response | Promise<Response>,
) {
  return http.post(apiUrl("/oauth/token/"), async ({ request }) => {
    const params = Object.fromEntries(new URLSearchParams(await request.text()));
    return respond(params, request);
  });
}

/** POST /api/v1/mobile/devices answering like the backend (201). */
export function devicesEndpoint(
  onRegister: (body: unknown, request: Request) => void = () => undefined,
) {
  return http.post(apiUrl("/api/v1/mobile/devices"), async ({ request }) => {
    const body: unknown = await request.json();
    onRegister(body, request);
    return HttpResponse.json(
      {
        id: "8a6f2d4e-0000-4000-8000-000000000001",
        device_id: (body as { device_id: string }).device_id,
        name: "iPhone 15 · Numo9 1.0.0",
        platform: "ios",
        model: "iPhone 15",
        os_version: "18.0",
        app_version: "1.0.0",
        push_enabled: false,
        is_current: true,
        last_seen_at: "2026-12-16T10:00:00Z",
        created_at: "2026-12-16T10:00:00Z",
      },
      { status: 201 },
    );
  });
}
