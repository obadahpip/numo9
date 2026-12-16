// Y-01-T29 / T31: platform-layer test setup (privacy, remote config). The small device stores of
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
