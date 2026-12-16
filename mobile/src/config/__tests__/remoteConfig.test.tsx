/**
 * Y-01-T31: remote config — tolerant parser, version compare, store links, cache, and the
 * acceptance: raising the minimum supported version shows the forced-update screen with a store
 * link (RNTL + MSW against GET /api/v1/mobile/config).
 */
import { act, fireEvent, screen, waitFor } from "@testing-library/react-native";
import { AppState, Text, type AppStateStatus } from "react-native";

import { renderWithProviders } from "@/test/render";
import { apiUrl, http, HttpResponse, server, TEST_API_BASE_URL } from "@/test/msw";

import {
  compareVersions,
  DEFAULT_REMOTE_CONFIG,
  FeatureUnavailable,
  fetchRemoteConfig,
  ForcedUpdateGate,
  isFeatureEnabled,
  isUpdateRequired,
  parseRemoteConfig,
  readCachedConfig,
  REMOTE_CONFIG_PATH,
  RemoteConfigProvider,
  storeLinks,
  useFeature,
  withFeature,
  writeCachedConfig,
  type RemoteConfigStorage,
} from "..";

function memoryStorage(): RemoteConfigStorage & { map: Map<string, string> } {
  const map = new Map<string, string>();
  return { map, getString: (k) => map.get(k), set: (k, v) => void map.set(k, v) };
}

const CONTRACT = {
  min_supported_version: { ios: "1.0.0", android: "1.0.0" },
  flags: { "mobile.capture": true, "mobile.approvals": false },
  urls: {
    support: "https://numo9.ca/support",
    privacy: "https://numo9.ca/privacy",
    status: "https://status.numo9.ca",
  },
};

describe("parseRemoteConfig", () => {
  test("the backend contract", () => {
    expect(parseRemoteConfig(CONTRACT)).toEqual({
      minSupportedVersion: { ios: "1.0.0", android: "1.0.0" },
      flags: { "mobile.capture": true, "mobile.approvals": false },
      urls: CONTRACT.urls,
    });
  });

  test("tolerant: envelope, camelCase, one version for both, flag shapes, junk dropped", () => {
    expect(
      parseRemoteConfig({
        data: {
          minSupportedVersion: "2.1",
          features: [
            { key: "a", enabled: false },
            { flag: "b", value: "true" },
            { key: "c" },
            "junk",
          ],
          urls: { support: "javascript:alert(1)", status: "https://s.example", extra: 3 },
          unknown: { nested: true },
        },
      }),
    ).toEqual({
      minSupportedVersion: { ios: "2.1", android: "2.1" },
      flags: { a: false, b: true },
      urls: { status: "https://s.example" },
    });
    expect(
      parseRemoteConfig({
        min_supported_version: { ios: "not-a-version", android: 3 },
        flags: { x: 0, y: "on", z: null },
      }),
    ).toEqual({
      minSupportedVersion: { ios: null, android: "3" },
      flags: { x: false, y: true },
      urls: {},
    });
  });

  test.each([null, "text", 42, [], { flags: "nope" }])("never throws on %p", (raw) => {
    expect(() => parseRemoteConfig(raw)).not.toThrow();
    expect(parseRemoteConfig(raw).flags).toEqual({});
  });
});

test.each([
  ["1.0.0", "1.0.0", 0],
  ["1.0.0", "1.0.1", -1],
  ["1.10.0", "1.9.9", 1],
  ["1.2", "1.2.0", 0],
  ["v2.0.0", "1.99.99", 1],
  ["1.2.0-beta.1", "1.2.0", -1],
  ["1.2.0", "1.2.0-rc.1", 1],
  ["1.2.0+42", "1.2.0", 0],
  ["abc", "1.0.0", null],
])("compareVersions(%s, %s) = %p", (a, b, expected) => {
  expect(compareVersions(a, b)).toBe(expected);
});

test("isUpdateRequired per platform; unknown version or platform never forces", () => {
  const config = parseRemoteConfig({ min_supported_version: { ios: "1.3.0", android: "1.0.0" } });
  expect(isUpdateRequired(config, "1.2.9", "ios")).toBe(true);
  expect(isUpdateRequired(config, "1.2.9", "android")).toBe(false);
  expect(isUpdateRequired(config, "1.3.0", "ios")).toBe(false);
  expect(isUpdateRequired(config, null, "ios")).toBe(false);
  expect(isUpdateRequired(config, "0.1.0", "web")).toBe(false);
  expect(isUpdateRequired(DEFAULT_REMOTE_CONFIG, "0.0.1", "ios")).toBe(false);
});

test("kill-switch: absent flag is on, false is off", () => {
  const config = parseRemoteConfig(CONTRACT);
  expect(isFeatureEnabled(config, "mobile.capture")).toBe(true);
  expect(isFeatureEnabled(config, "mobile.approvals")).toBe(false);
  expect(isFeatureEnabled(config, "mobile.unknown")).toBe(true);
});

test("store links per platform", () => {
  expect(storeLinks("android", "ca.numo9.app")).toEqual({
    primary: "market://details?id=ca.numo9.app",
    fallback: "https://play.google.com/store/apps/details?id=ca.numo9.app",
  });
  expect(storeLinks("ios", "ca.numo9.app", DEFAULT_REMOTE_CONFIG, "1234567890")).toEqual({
    primary: "itms-apps://apps.apple.com/app/id1234567890",
    fallback: "https://apps.apple.com/app/id1234567890",
  });
  expect(storeLinks("ios", "ca.numo9.app", DEFAULT_REMOTE_CONFIG, undefined).primary).toMatch(
    /^itms-apps:\/\/.*term=Numo9/,
  );
  const custom = parseRemoteConfig({ urls: { app_store: "https://apps.apple.com/ca/app/id9" } });
  expect(storeLinks("ios", "x", custom).primary).toBe("https://apps.apple.com/ca/app/id9");
});

test("fetchRemoteConfig sends X-Client and Accept-Language; HTTP errors throw", async () => {
  const seen: Headers[] = [];
  server.use(
    http.get(apiUrl(REMOTE_CONFIG_PATH), ({ request }) => {
      seen.push(request.headers);
      return HttpResponse.json(CONTRACT);
    }),
  );
  const config = await fetchRemoteConfig({
    baseUrl: `${TEST_API_BASE_URL}/`,
    clientHeader: "numo9-mobile/1.0.0 (ios 18.0)",
    locale: "fr-CA",
  });
  expect(config.flags["mobile.approvals"]).toBe(false);
  expect(seen[0]?.get("x-client")).toBe("numo9-mobile/1.0.0 (ios 18.0)");
  expect(seen[0]?.get("accept-language")).toBe("fr-CA");
  expect(seen[0]?.get("authorization")).toBeNull();

  server.use(http.get(apiUrl(REMOTE_CONFIG_PATH), () => new HttpResponse(null, { status: 503 })));
  await expect(fetchRemoteConfig({ baseUrl: TEST_API_BASE_URL })).rejects.toThrow("HTTP 503");
});

test("cache round trip; a corrupt cache is ignored", () => {
  const storage = memoryStorage();
  const config = parseRemoteConfig(CONTRACT);
  writeCachedConfig(storage, { config, fetchedAt: 123 });
  expect(readCachedConfig(storage)).toEqual({ config, fetchedAt: 123 });
  storage.set("remote-config.v1", "{not json");
  expect(readCachedConfig(storage)).toBeNull();
});

function serveMinimum(ios: string, flags: Record<string, boolean> = {}) {
  server.use(
    http.get(apiUrl(REMOTE_CONFIG_PATH), () =>
      HttpResponse.json({ ...CONTRACT, min_supported_version: { ios, android: ios }, flags }),
    ),
  );
}

const fetchConfig = ({ locale }: { locale: string }) =>
  fetchRemoteConfig({ baseUrl: TEST_API_BASE_URL, locale });

function captureAppState() {
  const listeners: ((state: AppStateStatus) => void)[] = [];
  jest.spyOn(AppState, "addEventListener").mockImplementation((_type, listener) => {
    listeners.push(listener as (state: AppStateStatus) => void);
    return { remove: () => undefined } as ReturnType<typeof AppState.addEventListener>;
  });
  return (state: AppStateStatus) => listeners.forEach((listener) => listener(state));
}

afterEach(() => jest.restoreAllMocks());

describe("forced update (acceptance)", () => {
  test("raising the minimum version shows the forced-update screen linking to the store", async () => {
    const emit = captureAppState();
    serveMinimum("1.0.0");
    const opened: string[] = [];
    const storage = memoryStorage();
    await renderWithProviders(
      <RemoteConfigProvider
        fetchConfig={fetchConfig}
        storage={storage}
        appVersion="1.2.0"
        platform="android"
        minIntervalMs={0}
      >
        <ForcedUpdateGate onOpenUrl={(url) => opened.push(url)} applicationId="ca.numo9.app">
          <Text>Home</Text>
        </ForcedUpdateGate>
      </RemoteConfigProvider>,
    );
    await waitFor(() => expect(storage.map.size).toBe(1));
    expect(screen.getByText("Home")).toBeTruthy();
    expect(screen.queryByTestId("forced-update")).toBeNull();

    // The server raises the minimum above 1.2.0; the app comes back to the foreground.
    serveMinimum("1.3.0");
    await act(async () => emit("active"));
    expect(await screen.findByTestId("forced-update")).toBeTruthy();
    expect(screen.queryByText("Home")).toBeNull();
    expect(screen.getByRole("header", { name: "Update Numo9 to continue" })).toBeTruthy();
    expect(
      screen.getByText("You have version 1.2.0. Version 1.3.0 or later is needed."),
    ).toBeTruthy();
    await fireEvent.press(screen.getByRole("button", { name: "Update on Google Play" }));
    expect(opened).toEqual(["market://details?id=ca.numo9.app"]);
    await fireEvent.press(screen.getByRole("button", { name: "Contact support" }));
    expect(opened[1]).toBe("https://numo9.ca/support");
  });

  test("the cached minimum applies at the next start before (and without) the network", async () => {
    const storage = memoryStorage();
    writeCachedConfig(storage, {
      config: parseRemoteConfig({ min_supported_version: { ios: "2.0.0" } }),
      fetchedAt: 1,
    });
    const failing = jest.fn(async () => {
      throw new Error("offline");
    });
    await renderWithProviders(
      <RemoteConfigProvider
        fetchConfig={failing}
        storage={storage}
        appVersion="1.9.0"
        platform="ios"
      >
        <ForcedUpdateGate onOpenUrl={() => undefined}>
          <Text>Home</Text>
        </ForcedUpdateGate>
      </RemoteConfigProvider>,
      { locale: "fr-CA" },
    );
    await waitFor(() => expect(failing).toHaveBeenCalled());
    expect(screen.getByTestId("forced-update")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Mettre à jour dans l’App Store" })).toBeTruthy();
  });

  test("a failed fetch keeps the app usable (no minimum known)", async () => {
    server.use(http.get(apiUrl(REMOTE_CONFIG_PATH), () => HttpResponse.error()));
    await renderWithProviders(
      <RemoteConfigProvider fetchConfig={fetchConfig} storage={memoryStorage()} appVersion="1.0.0">
        <ForcedUpdateGate>
          <Text>Home</Text>
        </ForcedUpdateGate>
      </RemoteConfigProvider>,
    );
    await act(async () => undefined);
    expect(screen.getByText("Home")).toBeTruthy();
  });
});

describe("kill-switch", () => {
  function Approvals() {
    return <Text>Approvals list</Text>;
  }
  const GatedApprovals = withFeature("mobile.approvals", { feature: "Approvals" })(Approvals);

  function Capture() {
    const on = useFeature("mobile.capture");
    return on ? <Text>Camera</Text> : <FeatureUnavailable />;
  }

  test("a switched-off feature shows 'temporarily unavailable', never a crash", async () => {
    serveMinimum("1.0.0", { "mobile.approvals": false });
    const storage = memoryStorage();
    const opened: string[] = [];
    await renderWithProviders(
      <RemoteConfigProvider fetchConfig={fetchConfig} storage={storage} appVersion="1.0.0">
        <GatedApprovals />
        <Capture />
      </RemoteConfigProvider>,
    );
    expect(await screen.findByText("Temporarily unavailable")).toBeTruthy();
    expect(screen.queryByText("Approvals list")).toBeNull();
    expect(screen.getByText(/^Approvals is switched off for a moment/)).toBeTruthy();
    expect(screen.getByText("Camera")).toBeTruthy();
    expect(GatedApprovals.displayName).toBe("withFeature(mobile.approvals)(Approvals)");
    void opened;
  });

  test("status link; French; outside a provider everything is on", async () => {
    const opened: string[] = [];
    const storage = memoryStorage();
    writeCachedConfig(storage, { config: parseRemoteConfig(CONTRACT), fetchedAt: 1 });
    await renderWithProviders(
      <RemoteConfigProvider
        fetchConfig={async () => parseRemoteConfig(CONTRACT)}
        storage={storage}
        appVersion="1.0.0"
      >
        <FeatureUnavailable onOpenUrl={(url) => opened.push(url)} />
      </RemoteConfigProvider>,
      { locale: "fr-CA" },
    );
    expect(screen.getByText("Temporairement non disponible")).toBeTruthy();
    await fireEvent.press(screen.getByRole("button", { name: "Consulter l’état du service" }));
    expect(opened).toEqual(["https://status.numo9.ca"]);

    await renderWithProviders(<GatedApprovals />);
    expect(screen.getByText("Approvals list")).toBeTruthy();
  });
});
