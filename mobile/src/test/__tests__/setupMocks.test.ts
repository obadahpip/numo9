// Y-01-T20 (wiring): the Jest setup files agree — one expo-secure-store mock serves both the data
// layer (encryption keys of the query cache and the send queue) and the auth layer (refresh
// token, biometric keychain items).
import * as SecureStore from "expo-secure-store";

import { expoSecureKeyProvider } from "@/storage";
import { expoSecureStorage } from "@/auth";

type MockSecureStore = typeof SecureStore & {
  __clear(): void;
  __setAuthOutcome(outcome: "ok" | "cancel" | "lockout"): void;
  __invalidateBiometricItems(): void;
};

const mock = () => jest.requireMock<MockSecureStore>("expo-secure-store");

beforeEach(() => mock().__clear());

test("the data layer's key store and the auth storage share one in-memory keychain", async () => {
  await expoSecureStorage.set("numo9.auth.email", "owner@birch.ca");
  expect(await SecureStore.getItemAsync("numo9.auth.email")).toBe("owner@birch.ca");
  const keys = expoSecureKeyProvider;
  await keys.setItem("numo9.storage-key.v1", "k".repeat(32));
  expect(await keys.getItem("numo9.storage-key.v1")).toBe("k".repeat(32));
  expect(SecureStore.getItem("numo9.storage-key.v1")).toBe("k".repeat(32));
  mock().__clear();
  expect(await keys.getItem("numo9.storage-key.v1")).toBeNull();
});

test("the auth extras are present (biometric items behind a prompt)", async () => {
  await SecureStore.setItemAsync("marker", "m", { requireAuthentication: true });
  expect(await SecureStore.getItemAsync("marker", { requireAuthentication: true })).toBe("m");
  expect(await SecureStore.getItemAsync("marker")).toBeNull(); // lives apart from plain items
  mock().__invalidateBiometricItems();
  expect(await SecureStore.getItemAsync("marker", { requireAuthentication: true })).toBeNull();
  expect(SecureStore.AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY).toBe(1);
});
