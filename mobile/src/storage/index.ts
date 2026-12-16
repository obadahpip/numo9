// Y-01-T22: device storage of the data layer — import from "@/storage".
export type { SecureKeyProvider } from "./contracts";
export { expoSecureKeyProvider, memorySecureKeyProvider } from "./secureKeys";
export {
  STATE_STORAGE_ID,
  STORAGE_KEY_NAME,
  newEncryptionKey,
  openEncryptedStorage,
  resetStorageForTests,
  setSecureKeyProvider,
  stateStorage,
  storageEncryptionKey,
  type MMKV,
} from "./mmkv";
