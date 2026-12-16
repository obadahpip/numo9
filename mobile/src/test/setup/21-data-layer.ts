// Y-01-T22…T25: native modules of the data layer, for every Jest file.
// - @react-native-community/netinfo: a controllable connection (online by default); tests switch
//   it with setNetworkOnline() from src/test/net.ts.
// - expo-secure-store: an in-memory keychain (the encryption key of the query cache and queue).
// - expo-task-manager / expo-background-task: recorded calls; the task body is callable through
//   src/test/net.ts runBackgroundTask().
interface MockNetState {
  type: string;
  isConnected: boolean | null;
  isInternetReachable: boolean | null;
  details: null;
}

jest.mock("@react-native-community/netinfo", () => {
  let state: MockNetState = {
    type: "wifi",
    isConnected: true,
    isInternetReachable: true,
    details: null,
  };
  const listeners = new Set<(state: MockNetState) => void>();
  const api = {
    configure: jest.fn(),
    fetch: jest.fn(async () => state),
    refresh: jest.fn(async () => state),
    addEventListener: jest.fn((listener: (state: MockNetState) => void) => {
      listeners.add(listener);
      listener(state);
      return () => listeners.delete(listener);
    }),
    useNetInfo: () => state,
  };
  return {
    __esModule: true,
    default: api,
    ...api,
    NetInfoMockNetStateType: {
      none: "none",
      unknown: "unknown",
      wifi: "wifi",
      cellular: "cellular",
    },
    /** Test-only: change the connection and notify listeners. */
    __setState(next: Partial<MockNetState>) {
      state = { ...state, ...next };
      listeners.forEach((listener) => listener(state));
    },
    __getState: () => state,
  };
});

jest.mock("expo-secure-store", () => {
  const items = new Map<string, string>();
  return {
    AFTER_FIRST_UNLOCK: 0,
    AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY: 1,
    WHEN_UNLOCKED: 5,
    WHEN_UNLOCKED_THIS_DEVICE_ONLY: 6,
    isAvailableAsync: async () => true,
    getItemAsync: jest.fn(async (key: string) => items.get(key) ?? null),
    setItemAsync: jest.fn(async (key: string, value: string) => {
      items.set(key, value);
    }),
    deleteItemAsync: jest.fn(async (key: string) => {
      items.delete(key);
    }),
    getItem: (key: string) => items.get(key) ?? null,
    setItem: (key: string, value: string) => {
      items.set(key, value);
    },
    __clear: () => items.clear(),
  };
});

type MockTaskExecutor = (taskBody: { data: unknown; error: null }) => unknown;

jest.mock("expo-task-manager", () => {
  const tasks = new Map<string, MockTaskExecutor>();
  return {
    defineTask: jest.fn((name: string, executor: MockTaskExecutor) => tasks.set(name, executor)),
    isTaskDefined: (name: string) => tasks.has(name),
    isTaskRegisteredAsync: jest.fn(async () => false),
    unregisterTaskAsync: jest.fn(async () => undefined),
    __runTask: (name: string) => tasks.get(name)?.({ data: null, error: null }),
  };
});

jest.mock("expo-background-task", () => ({
  BackgroundTaskStatus: { Restricted: 1, Available: 2 },
  BackgroundTaskResult: { Success: 1, Failed: 2 },
  getStatusAsync: jest.fn(async () => 2),
  registerTaskAsync: jest.fn(async () => undefined),
  unregisterTaskAsync: jest.fn(async () => undefined),
}));
