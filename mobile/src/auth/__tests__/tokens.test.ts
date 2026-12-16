// Y-01-T18: secure token storage, refresh-token rotation with a single-flight refresh, sign-out.
import * as SecureStore from "expo-secure-store";

import { createApiClient } from "@/api";
import { createSession, registerSignOutHook } from "@/auth";
import { createTestSession, devicesEndpoint, tokenEndpoint, tokenResponse } from "@/test/auth";
import { apiUrl, http, HttpResponse, server, TEST_API_BASE_URL } from "@/test/msw";

const ME = "/api/v1/me";

function clock(start = Date.UTC(2026, 11, 16, 10)) {
  const c = { t: start, now: () => c.t, advance: (ms: number) => (c.t += ms) };
  return c;
}

/** A signed-in session (password grant + device registration answered by MSW). */
async function signedIn(options: Parameters<typeof createTestSession>[0] = {}) {
  server.use(
    tokenEndpoint((params) =>
      params.grant_type === "password" ? HttpResponse.json(tokenResponse()) : HttpResponse.error(),
    ),
    devicesEndpoint(),
  );
  const ctx = createTestSession(options);
  await ctx.session.store.getState().restore();
  await expect(ctx.session.store.getState().signIn("dana@maple.ca", "correct horse")).resolves.toBe(
    "signedIn",
  );
  server.resetHandlers();
  return ctx;
}

function apiFor(session: ReturnType<typeof createTestSession>["session"]) {
  return createApiClient({
    tokens: session.tokens,
    baseUrl: TEST_API_BASE_URL,
    clientHeader: "numo9-mobile/1.0.0 (ios 18.0)",
  });
}

describe("refresh-token rotation, single flight", () => {
  test("10 parallel requests with an expired access token → exactly ONE refresh", async () => {
    const c = clock();
    const { session, storage } = await signedIn({ now: c.now });
    const oldRefresh = await storage.get("numo9.auth.refreshToken");
    c.advance(3601_000); // the 1-hour access token has expired

    const refreshCalls: Record<string, string>[] = [];
    const seen: (string | null)[] = [];
    server.use(
      tokenEndpoint(async (params) => {
        refreshCalls.push(params);
        await new Promise((resolve) => setTimeout(resolve, 20));
        return HttpResponse.json({ ...tokenResponse(), access_token: "access-renewed" });
      }),
      http.get(apiUrl(ME), ({ request }) => {
        seen.push(request.headers.get("Authorization"));
        return request.headers.get("Authorization") === "Bearer access-renewed"
          ? HttpResponse.json({ ok: true })
          : HttpResponse.json({ code: "auth.token_invalid" }, { status: 401 });
      }),
    );

    const api = apiFor(session);
    const results = await Promise.all(Array.from({ length: 10 }, () => api.GET(ME as never)));

    expect(refreshCalls).toHaveLength(1);
    expect(refreshCalls[0]).toEqual({
      grant_type: "refresh_token",
      client_id: "numo9-mobile",
      refresh_token: oldRefresh,
    });
    expect(results.every((r) => r.response.status === 200)).toBe(true);
    expect(seen).toEqual(Array(10).fill("Bearer access-renewed"));
    // Rotation: the new refresh token replaced the used one in the keychain.
    const rotated = await storage.get("numo9.auth.refreshToken");
    expect(rotated).not.toBe(oldRefresh);
    expect(rotated).toMatch(/^refresh-/);
  });

  test("10 parallel 401s (token expired server-side, clock skew) → one refresh, all retried", async () => {
    const c = clock();
    const { session } = await signedIn({ now: c.now });
    c.advance(600_000); // the app still believes its token valid
    let refreshes = 0;
    server.use(
      tokenEndpoint(async () => {
        refreshes += 1;
        await new Promise((resolve) => setTimeout(resolve, 20));
        return HttpResponse.json({ ...tokenResponse(), access_token: "access-renewed" });
      }),
      http.get(apiUrl(ME), ({ request }) =>
        request.headers.get("Authorization") === "Bearer access-renewed"
          ? HttpResponse.json({ ok: true })
          : HttpResponse.json({ code: "auth.token_invalid" }, { status: 401 }),
      ),
    );
    const api = apiFor(session);
    const results = await Promise.all(Array.from({ length: 10 }, () => api.GET(ME as never)));
    expect(refreshes).toBe(1);
    expect(results.map((r) => r.response.status)).toEqual(Array(10).fill(200));
    expect(session.store.getState().status).toBe("signedIn");
  });

  test("a 401 that arrives just after a refresh reuses the new token (no second rotation)", async () => {
    const c = clock();
    const { session } = await signedIn({ now: c.now });
    c.advance(600_000);
    let refreshes = 0;
    server.use(
      tokenEndpoint(() => {
        refreshes += 1;
        return HttpResponse.json(tokenResponse());
      }),
    );
    const first = await session.tokens.refresh();
    c.advance(1_000);
    const second = await session.tokens.refresh();
    expect(refreshes).toBe(1);
    expect(second).toBe(first);
    c.advance(10_000); // later 401s do refresh again
    await session.tokens.refresh();
    expect(refreshes).toBe(2);
  });

  test("refused refresh token (rotated elsewhere / revoked) → signed out, keychain cleared, hooks run", async () => {
    const c = clock();
    const { session, storage } = await signedIn({ now: c.now });
    c.advance(3601_000);
    const hook = jest.fn();
    const unregister = registerSignOutHook(hook);
    server.use(
      tokenEndpoint(() =>
        HttpResponse.json(
          { error: "invalid_grant", error_description: "Invalid refresh token" },
          { status: 400 },
        ),
      ),
      http.get(apiUrl(ME), () => HttpResponse.json({}, { status: 401 })),
    );
    await apiFor(session).GET(ME as never);
    await new Promise((resolve) => setTimeout(resolve, 0));
    const state = session.store.getState();
    expect(state.status).toBe("signedOut");
    expect(state.endedReason).toBe("session_ended");
    expect(await storage.get("numo9.auth.refreshToken")).toBeNull();
    expect(hook).toHaveBeenCalledTimes(1);
    expect(hook).toHaveBeenCalledWith("session_ended");
    unregister();
  });

  test("offline refresh keeps the session (no sign-out on a network blip)", async () => {
    const c = clock();
    const { session, storage } = await signedIn({ now: c.now });
    c.advance(3601_000);
    server.use(
      tokenEndpoint(() => HttpResponse.error()),
      http.get(apiUrl(ME), () => HttpResponse.json({}, { status: 401 })),
    );
    const result = await apiFor(session).GET(ME as never);
    expect(result.response.status).toBe(401);
    expect(session.store.getState().status).toBe("signedIn");
    expect(await storage.get("numo9.auth.refreshToken")).not.toBeNull();
  });
});

describe("sign-out", () => {
  test("revokes this device on the server, clears the keychain (installation id kept), runs every hook", async () => {
    const { session, storage } = await signedIn();
    expect(await storage.get("numo9.auth.deviceId")).toBe("8a6f2d4e-0000-4000-8000-000000000001");
    const revoked: (string | null)[] = [];
    server.use(
      http.delete(apiUrl("/api/v1/mobile/devices/:id"), ({ request, params }) => {
        revoked.push(`${String(params.id)} ${request.headers.get("Authorization")}`);
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const failing = registerSignOutHook(() => {
      throw new Error("cache purge failed");
    });
    const purge = jest.fn();
    const unregister = registerSignOutHook(purge);

    await session.store.getState().signOut();

    expect(revoked).toHaveLength(1);
    expect(revoked[0]).toMatch(/^8a6f2d4e-0000-4000-8000-000000000001 Bearer access-\d+$/);
    expect(purge).toHaveBeenCalledWith("user");
    expect(session.store.getState().status).toBe("signedOut");
    expect(session.store.getState().endedReason).toBeNull();
    expect(session.tokens.peekAccessToken()).toBeNull();
    const left = storage.snapshot();
    expect(Object.keys(left)).toEqual(["numo9.auth.installationId"]);
    failing();
    unregister();
  });

  test("offline sign-out still clears everything on the phone", async () => {
    const { session, storage } = await signedIn();
    server.use(http.delete(apiUrl("/api/v1/mobile/devices/:id"), () => HttpResponse.error()));
    await session.store.getState().signOut();
    expect(await storage.get("numo9.auth.refreshToken")).toBeNull();
    expect(session.store.getState().status).toBe("signedOut");
  });

  test("without a registered device the refresh token is revoked instead (RFC 7009)", async () => {
    const { session, storage } = await signedIn();
    await storage.remove("numo9.auth.deviceId");
    const refresh = await storage.get("numo9.auth.refreshToken");
    let body = "";
    server.use(
      http.post(apiUrl("/oauth/revoke/"), async ({ request }) => {
        body = await request.text();
        return new HttpResponse(null, { status: 200 });
      }),
    );
    await session.store.getState().signOut();
    expect(Object.fromEntries(new URLSearchParams(body))).toEqual({
      token: refresh,
      token_type_hint: "refresh_token",
      client_id: "numo9-mobile",
    });
  });

  test("a refresh still in flight at sign-out does not bring the tokens back", async () => {
    const c = clock();
    const { session, storage } = await signedIn({ now: c.now });
    c.advance(3601_000);
    let release: () => void = () => undefined;
    server.use(
      tokenEndpoint(
        () =>
          new Promise<Response>((resolve) => {
            release = () => resolve(HttpResponse.json(tokenResponse()));
          }),
      ),
    );
    const pending = session.tokens.getAccessToken();
    await new Promise((resolve) => setTimeout(resolve, 10));
    await session.store.getState().signOut("session_ended");
    release();
    await pending;
    expect(await storage.get("numo9.auth.refreshToken")).toBeNull();
    expect(session.tokens.peekAccessToken()).toBeNull();
  });
});

describe("session states", () => {
  test("restore: no refresh token → signedOut; token → signedIn; token + biometric unlock → locked", async () => {
    const a = createTestSession();
    await a.session.store.getState().restore();
    expect(a.session.store.getState().status).toBe("signedOut");

    server.use(devicesEndpoint());
    const b = createTestSession({
      initial: { "numo9.auth.refreshToken": "r", "numo9.auth.deviceId": "d" },
    });
    await b.session.store.getState().restore();
    expect(b.session.store.getState().status).toBe("signedIn");

    const c = createTestSession({
      initial: {
        "numo9.auth.refreshToken": "r",
        "numo9.auth.biometric": JSON.stringify({ marker: "m", level: 3, types: [2] }),
      },
    });
    await c.session.store.getState().restore();
    expect(c.session.store.getState().status).toBe("locked");
  });

  test("the default storage is the keychain: refresh token only in expo-secure-store, this-device-only", async () => {
    server.use(
      tokenEndpoint(() => HttpResponse.json(tokenResponse())),
      devicesEndpoint(),
    );
    const session = createSession({
      baseUrl: TEST_API_BASE_URL,
      clientHeader: "numo9-mobile/1.0.0 (ios 18.0)",
    });
    await session.store.getState().signIn("dana@maple.ca", "pw");
    const mock = SecureStore as unknown as {
      __items: () => { plain: Record<string, string> };
      setItemAsync: jest.Mock;
    };
    expect(mock.__items().plain["numo9.auth.refreshToken"]).toMatch(/^refresh-/);
    const call = mock.setItemAsync.mock.calls.find(([key]) => key === "numo9.auth.refreshToken");
    expect(call?.[2]).toEqual({
      keychainAccessible: SecureStore.AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY,
    });
    await session.store.getState().signOut("session_ended");
    expect(mock.__items().plain["numo9.auth.refreshToken"]).toBeUndefined();
  });
});
