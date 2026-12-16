// Y-01-T16: this installation, as POST /api/v1/mobile/devices wants it (numo9.mobile.api).
import * as Application from "expo-application";
import Constants from "expo-constants";
import * as Crypto from "expo-crypto";
import * as Device from "expo-device";
import { Platform } from "react-native";

import type { DeviceRegistration } from "./http";
import { KEYS, type SecureStorage } from "./storage";

/** The installation id (made once, kept in the keychain, kept at sign-out). */
export async function installationId(storage: SecureStorage): Promise<string> {
  const existing = await storage.get(KEYS.installationId);
  if (existing !== null) return existing;
  const id = Crypto.randomUUID();
  await storage.set(KEYS.installationId, id);
  return id;
}

/** The registration body for this phone (push token: set later by the push layer). */
export async function deviceRegistration(storage: SecureStorage): Promise<DeviceRegistration> {
  const version = Application.nativeApplicationVersion ?? Constants.expoConfig?.version ?? "1.0.0";
  return {
    device_id: await installationId(storage),
    platform: Platform.OS === "android" ? "android" : "ios",
    model: (Device.modelName ?? "").slice(0, 100),
    os_version: (Device.osVersion ?? String(Platform.Version)).slice(0, 32),
    app_version: version,
  };
}
