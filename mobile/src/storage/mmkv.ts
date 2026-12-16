// Y-01-T22: MMKV instances of the data layer.
//
// - stateStorage(): plain MMKV ("numo9.state") for small non-sensitive app state (the active
//   organisation id and role), read synchronously at start.
// - openEncryptedStorage(id): MMKV encrypted with AES-256 and a random key generated once per
//   device and kept in the secure store (SecureKeyProvider). Used by the query cache and the
//   send queue — they hold organisation data.
import * as Crypto from "expo-crypto";
import { createMMKV, type MMKV } from "react-native-mmkv";

import type { SecureKeyProvider } from "./contracts";
import { expoSecureKeyProvider } from "./secureKeys";

export type { MMKV };

/** Secure-store entry holding the MMKV encryption key. */
export const STORAGE_KEY_NAME = "numo9.storage-key.v1";
export const STATE_STORAGE_ID = "numo9.state";

let state: MMKV | null = null;
const encrypted = new Map<string, Promise<MMKV>>();
let keyPromise: Promise<string> | null = null;
let keyProvider: SecureKeyProvider = expoSecureKeyProvider;

/** Use another secure store for the encryption key (tests, before any storage is opened). */
export function setSecureKeyProvider(provider: SecureKeyProvider): void {
  keyProvider = provider;
  keyPromise = null;
  encrypted.clear();
}

export function stateStorage(): MMKV {
  state ??= createMMKV({ id: STATE_STORAGE_ID });
  return state;
}

/** 32 characters (24 random bytes, base64url) — an AES-256 key for MMKV. */
export function newEncryptionKey(): string {
  const bytes = Crypto.getRandomBytes(24);
  let binary = "";
  bytes.forEach((byte) => {
    binary += String.fromCharCode(byte);
  });
  return btoa(binary).replaceAll("+", "-").replaceAll("/", "_");
}

/** The device's storage key: read from the secure store, created on first use. */
export function storageEncryptionKey(): Promise<string> {
  keyPromise ??= (async () => {
    const existing = await keyProvider.getItem(STORAGE_KEY_NAME);
    if (existing) return existing;
    const created = newEncryptionKey();
    await keyProvider.setItem(STORAGE_KEY_NAME, created);
    return created;
  })().catch((error: unknown) => {
    keyPromise = null;
    throw error;
  });
  return keyPromise;
}

/** The encrypted MMKV instance `id` (opened once). Rejects when the secure store fails. */
export function openEncryptedStorage(id: string): Promise<MMKV> {
  let opening = encrypted.get(id);
  if (!opening) {
    opening = storageEncryptionKey().then((encryptionKey) =>
      createMMKV({ id, encryptionKey, encryptionType: "AES-256" }),
    );
    opening.catch(() => encrypted.delete(id));
    encrypted.set(id, opening);
  }
  return opening;
}

/** Test-only: forget opened instances (the mock's data is reset by resetMockMMKV()). */
export function resetStorageForTests(): void {
  state = null;
  encrypted.clear();
  keyPromise = null;
}
