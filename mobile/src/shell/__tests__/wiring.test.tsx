// Y-01-T20 (wiring): the root composition — the real app/_layout.tsx mounts, session restore
// routes, the query keys carry the signed-in user, sign-out purges every layer, telemetry gets
// the user, the forced-update gate comes before sign-in.
import { act, render, screen, waitFor } from "@testing-library/react-native";
import { ExpoRoot } from "expo-router/build/ExpoRoot";
import { getMockContext } from "expo-router/testing-library";
import path from "node:path";

import { DEFAULT_REMOTE_CONFIG } from "@/config";
import { currentUserId, getQueryClient, userIdOfKey } from "@/query";
import { signedInUserKey, useShellPrefs, userKeyForEmail } from "@/shell";
import { useOrgStore } from "@/state";
import { resetMockMMKV } from "@/test/mmkv";
import { server } from "@/test/msw";
import { ORG_IDS, organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";

// The root layout's telemetry calls, observed (telemetry itself is off in Jest: no DSN).
jest.mock("@/telemetry", () => ({
  ...jest.requireActual<object>("@/telemetry"),
  initTelemetry: jest.fn(() => false),
  setTelemetryUser: jest.fn(async () => "hashed"),
  clearTelemetryUser: jest.fn(),
}));
const telemetry = jest.requireMock<{
  initTelemetry: jest.Mock;
  setTelemetryUser: jest.Mock;
  clearTelemetryUser: jest.Mock;
}>("@/telemetry");

// The app-wide client's gc timers (24 h) would keep Jest alive.
afterEach(() => getQueryClient().clear());

beforeEach(() => {
  jest.clearAllMocks();
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
});

describe("userKeyForEmail", () => {
  test("FNV-1a 64 of the normalised address, never the address itself", () => {
    // Reference vector: FNV-1a 64 of "a" = af63dc4c8601ec8c.
    expect(userKeyForEmail("a")).toBe("eaf63dc4c8601ec8c");
    expect(userKeyForEmail(" Owner@Birch.CA ")).toBe(userKeyForEmail("owner@birch.ca"));
    expect(userKeyForEmail("owner@birch.ca")).not.toBe(userKeyForEmail("ada@birch.ca"));
    expect(userKeyForEmail("owner@birch.ca")).toMatch(/^e[0-9a-f]{16}$/);
  });
});

describe("root composition", () => {
  test("the real root layout mounts every provider and routes a signed-out phone to sign-in", async () => {
    process.env.EXPO_ROUTER_IMPORT_MODE = "sync";
    const context = getMockContext(path.join(__dirname, "..", "..", "..", "app"));
    await render(<ExpoRoot context={context} location="/" />);
    expect(await screen.findByTestId("sign-in", {}, { timeout: 5000 })).toBeTruthy();
    expect(telemetry.initTelemetry).toHaveBeenCalledTimes(1);
  });

  test("signed in: query keys carry the person, telemetry knows them, the profile language is kept", async () => {
    const setUser = telemetry.setTelemetryUser;
    server.use(
      ...shellEndpoints({
        organisations: [organisation()],
        me: { email: "owner@birch.ca", name: "Ada Birch", locale: "fr-ca" },
      }),
    );
    const { session } = await signedInSession("owner@birch.ca");
    const app = await renderApp({ session });
    await waitFor(() => expect(app.getPathname()).toBe("/home"));

    const user = userKeyForEmail("owner@birch.ca");
    expect(signedInUserKey()).toBe(user);
    expect(currentUserId()).toBe(user);
    const keys = app.queryClient
      .getQueryCache()
      .getAll()
      .map((q) => q.queryKey);
    expect(keys.length).toBeGreaterThan(0);
    for (const key of keys) expect(userIdOfKey(key)).toBe(user);

    await waitFor(() =>
      expect(setUser).toHaveBeenCalledWith({
        id: user,
        name: "Ada Birch",
        email: "owner@birch.ca",
      }),
    );
    expect(useShellPrefs.getState().profileLocale).toBe("fr-ca");
  });

  test("sign-out purges the cache, the active organisation, the preferences and the user", async () => {
    const clearUser = telemetry.clearTelemetryUser;
    server.use(...shellEndpoints({ organisations: [organisation()] }));
    const { session } = await signedInSession();
    // purgeAll() works on the app-wide client: render the app with it.
    const queryClient = getQueryClient();
    const app = await renderApp({ session, queryClient });
    await waitFor(() => expect(app.getPathname()).toBe("/home"));
    expect(useOrgStore.getState().activeOrgId).toBe(ORG_IDS.birch);
    useShellPrefs.getState().setExperience(ORG_IDS.birch, "owner");
    expect(queryClient.getQueryCache().getAll().length).toBeGreaterThan(0);

    await act(async () => {
      await session.store.getState().signOut("user");
    });

    await waitFor(() => expect(app.getPathname()).toBe("/sign-in"));
    // Nothing cached remains (still-mounted shell queries re-subscribe empty and disabled).
    const left = queryClient.getQueryCache().getAll();
    expect(left.filter((q) => q.state.data !== undefined)).toEqual([]);
    expect(left.every((q) => q.state.fetchStatus === "idle")).toBe(true);
    expect(useOrgStore.getState().activeOrgId).toBeNull();
    expect(useShellPrefs.getState().experienceByOrg).toEqual({});
    expect(signedInUserKey()).toBeNull();
    expect(clearUser).toHaveBeenCalled();
  });

  test("the forced-update gate shows before sign-in", async () => {
    server.use(...shellEndpoints({ organisations: [organisation()] }));
    const { session } = await signedInSession();
    await renderApp({
      session,
      fetchConfig: async () => ({
        ...DEFAULT_REMOTE_CONFIG,
        minSupportedVersion: { ios: "9.0.0", android: "9.0.0" },
      }),
    });
    expect(await screen.findByTestId("forced-update")).toBeTruthy();
  });
});
