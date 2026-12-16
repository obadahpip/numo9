// Y-01-T22: what the data layer needs from secure storage, injected so it does not depend on the
// auth layer (Y-01-T16 owns tokens; this is only the device-local encryption key).

/** A small key/value secure store (Keychain / Keystore). */
export interface SecureKeyProvider {
  getItem(key: string): Promise<string | null>;
  setItem(key: string, value: string): Promise<void>;
  deleteItem(key: string): Promise<void>;
}
