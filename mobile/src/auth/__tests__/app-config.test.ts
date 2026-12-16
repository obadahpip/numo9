// Y-01-T19: Face ID needs its purpose string in the binary (else iOS terminates the app on the
// first Face ID prompt); the keychain plugin is configured the same way.
import type { ExpoConfig } from "expo/config";

import buildConfig, { FACE_ID_PURPOSE } from "../../../app.config";

test("Face ID purpose string for expo-local-authentication and expo-secure-store", () => {
  const cfg: ExpoConfig = buildConfig({ config: {} } as Parameters<typeof buildConfig>[0]);
  for (const name of ["expo-local-authentication", "expo-secure-store"]) {
    const entry = (cfg.plugins ?? []).find((p) => Array.isArray(p) && p[0] === name);
    expect(entry).toEqual([name, { faceIDPermission: FACE_ID_PURPOSE }]);
  }
  expect(FACE_ID_PURPOSE).toMatch(/Face ID/);
});
