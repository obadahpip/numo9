// Y-01-T22: react-native-mmkv 4 is a Nitro module (no native side under Jest). This mock keeps
// every instance in an in-memory Map per id, shared across createMMKV() calls with the same id —
// so a test can "restart the app" by creating the instance again and reading what was written.
// The data survives between tests of one file unless the test calls resetMockMMKV()
// (src/test/mmkv.ts); every file starts empty (module registry is per file).
type MockValue = boolean | string | number | ArrayBuffer;
interface MockInstance {
  data: Map<string, MockValue>;
  encryptionKey: string | undefined;
  listeners: Set<(key: string) => void>;
}

jest.mock("react-native-mmkv", () => {
  const instances = new Map<string, MockInstance>();
  const DEFAULT_ID = "mmkv.default";

  function instanceFor(id: string, encryptionKey: string | undefined): MockInstance {
    let instance = instances.get(id);
    if (!instance) {
      instance = { data: new Map(), encryptionKey, listeners: new Set() };
      instances.set(id, instance);
    } else if (instance.encryptionKey !== encryptionKey) {
      // Real MMKV cannot read an encrypted file with another key: it starts empty.
      instance.data.clear();
      instance.encryptionKey = encryptionKey;
    }
    return instance;
  }

  function createMMKV(configuration?: { id: string; encryptionKey?: string }) {
    const id = configuration?.id ?? DEFAULT_ID;
    const instance = instanceFor(id, configuration?.encryptionKey);
    const notify = (key: string) => instance.listeners.forEach((listener) => listener(key));
    const typed = <T extends MockValue>(key: string, kind: string): T | undefined => {
      const value = instance.data.get(key);
      if (kind === "buffer") return value instanceof ArrayBuffer ? (value as T) : undefined;
      return typeof value === kind ? (value as T) : undefined;
    };
    return {
      id,
      get length() {
        return instance.data.size;
      },
      get size() {
        return instance.data.size;
      },
      get byteSize() {
        let total = 0;
        instance.data.forEach((value, key) => {
          total += key.length + (typeof value === "string" ? value.length : 8);
        });
        return total;
      },
      isReadOnly: false,
      get isEncrypted() {
        return instance.encryptionKey !== undefined;
      },
      set(key: string, value: MockValue) {
        instance.data.set(key, value);
        notify(key);
      },
      getBoolean: (key: string) => typed<boolean>(key, "boolean"),
      getString: (key: string) => typed<string>(key, "string"),
      getNumber: (key: string) => typed<number>(key, "number"),
      getBuffer: (key: string) => typed<ArrayBuffer>(key, "buffer"),
      contains: (key: string) => instance.data.has(key),
      remove(key: string) {
        const existed = instance.data.delete(key);
        if (existed) notify(key);
        return existed;
      },
      getAllKeys: () => [...instance.data.keys()],
      clearAll() {
        const keys = [...instance.data.keys()];
        instance.data.clear();
        keys.forEach(notify);
      },
      recrypt(key: string | undefined) {
        instance.encryptionKey = key;
      },
      encrypt(key: string) {
        instance.encryptionKey = key;
      },
      decrypt() {
        instance.encryptionKey = undefined;
      },
      trim: () => undefined,
      checkContentChanged: () => undefined,
      addOnValueChangedListener(listener: (key: string) => void) {
        instance.listeners.add(listener);
        return { remove: () => instance.listeners.delete(listener) };
      },
      importAllFrom: () => 0,
      name: "MMKV",
      equals: () => false,
      dispose: () => undefined,
      toString: () => `MMKV(${id})`,
    };
  }

  return {
    createMMKV,
    existsMMKV: (id: string) => instances.has(id),
    deleteMMKV: (id: string) => instances.delete(id),
    /** Test-only (src/test/mmkv.ts): forget every instance. */
    __resetMockMMKV: () => instances.clear(),
    /** Test-only: the raw entries of an instance (to assert what is on "disk"). */
    __mockMMKVEntries: (id: string) => new Map(instances.get(id)?.data ?? []),
  };
});
