// Y-01-T22: helpers for the in-memory react-native-mmkv mock (src/test/setup/20-mmkv.ts).
import { resetStorageForTests } from "@/storage";

interface MockModule {
  __resetMockMMKV(): void;
  __mockMMKVEntries(id: string): Map<string, unknown>;
}

const mock = () => jest.requireMock<MockModule>("react-native-mmkv");

/** Forget every MMKV instance and the data layer's open handles (a fresh install). */
export function resetMockMMKV(): void {
  mock().__resetMockMMKV();
  resetStorageForTests();
}

/** What an MMKV instance holds "on disk". */
export function mmkvEntries(id: string): Map<string, unknown> {
  return mock().__mockMMKVEntries(id);
}
