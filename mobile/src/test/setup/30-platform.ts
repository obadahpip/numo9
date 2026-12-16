// Y-01-T29 / T30 / T31: platform-layer test setup (privacy, telemetry, remote config). The small device stores of
// src/config/storage.ts are in memory and emptied before each test; MMKV is never loaded.
jest.mock("@/config/storage", () => {
  const stores = new Map<string, Map<string, string>>();
  const deviceStore = (id: string) => {
    let memory = stores.get(id);
    if (!memory) {
      memory = new Map<string, string>();
      stores.set(id, memory);
    }
    const map = memory;
    return {
      getString: (key: string) => map.get(key),
      set: (key: string, value: string) => void map.set(key, value),
    };
  };
  return { deviceStore, __resetDeviceStores: () => stores.clear() };
});

beforeEach(() => {
  const storage = jest.requireMock<{ __resetDeviceStores: () => void }>("@/config/storage");
  storage.__resetDeviceStores();
});

// Y-01-T30: the Sentry SDK (ESM @sentry/core, native module) is not loaded in Jest; telemetry is
// off in tests anyway (no DSN). A test that checks SDK calls mocks it again with its own spies.
jest.mock("@sentry/react-native", () => ({
  init: jest.fn(),
  setUser: jest.fn(),
  captureException: jest.fn(() => null),
  addBreadcrumb: jest.fn(),
  wrap: jest.fn(<T>(component: T) => component),
  expoRouterIntegration: jest.fn(() => ({ name: "ExpoRouter" })),
}));
