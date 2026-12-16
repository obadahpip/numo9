/**
 * Y-04-T07: privacy declarations — the iOS privacy manifest, the permission texts (EN / FR) and the
 * data inventory in docs/mobile/privacy-declarations.md must agree.
 */
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { join } from "node:path";

import type { ExpoConfig } from "expo/config";

import buildConfig, {
  CAMERA_PURPOSE,
  FACE_ID_PURPOSE,
  NATIVE_LOCALES,
  PHOTOS_PURPOSE,
  PRIVACY_MANIFEST,
} from "../../app.config";

const MOBILE = join(__dirname, "..", "..");
const DOC = readFileSync(join(MOBILE, "..", "docs", "mobile", "privacy-declarations.md"), "utf8");

type Strings = { ios: Record<string, string> };
const readStrings = (path: string): Strings =>
  JSON.parse(readFileSync(join(MOBILE, path), "utf8")) as Strings;

function config(): ExpoConfig {
  return buildConfig({ config: {} } as Parameters<typeof buildConfig>[0]);
}

function pluginOptions(cfg: ExpoConfig, name: string): Record<string, unknown> {
  const entry = (cfg.plugins ?? []).find((p) => (Array.isArray(p) ? p[0] : p) === name);
  if (!Array.isArray(entry)) throw new Error(`plugin ${name} has no options`);
  return entry[1] as Record<string, unknown>;
}

describe("iOS privacy manifest", () => {
  test("is in the app config: no tracking, every collected type linked and for app functionality", () => {
    const manifest = config().ios?.privacyManifests;
    expect(manifest).toEqual(PRIVACY_MANIFEST);
    expect(manifest?.NSPrivacyTracking).toBe(false);
    expect(manifest?.NSPrivacyTrackingDomains).toEqual([]);
    for (const type of manifest?.NSPrivacyCollectedDataTypes ?? []) {
      expect(type).toMatchObject({
        NSPrivacyCollectedDataTypeLinked: true,
        NSPrivacyCollectedDataTypeTracking: false,
        NSPrivacyCollectedDataTypePurposes: ["NSPrivacyCollectedDataTypePurposeAppFunctionality"],
      });
    }
  });

  test("collected data types are exactly the ones of the data inventory document", () => {
    const documented = new Set(DOC.match(/NSPrivacyCollectedDataType[A-Z]\w+/g));
    const declared = new Set(
      PRIVACY_MANIFEST.NSPrivacyCollectedDataTypes.map((t) => t.NSPrivacyCollectedDataType),
    );
    expect(declared.size).toBe(10);
    expect([...declared].sort()).toEqual([...documented].sort());
  });

  test("required-reason APIs: every category and reason of the linked native code is declared", () => {
    const out = execFileSync(
      process.execPath,
      [join(MOBILE, "scripts", "privacy-scan.mjs"), "--json"],
      {
        cwd: MOBILE,
        encoding: "utf8",
        timeout: 60_000,
      },
    );
    const result = JSON.parse(out) as {
      modules: { name: string }[];
      app: Record<string, string[]>;
      problems: string[];
    };
    expect(result.problems).toEqual([]);
    expect(result.modules.map((m) => m.name)).toEqual(
      expect.arrayContaining(["react-native", "expo-file-system", "expo-constants"]),
    );
    // The document's table lists the same reasons.
    for (const [category, reasons] of Object.entries(result.app)) {
      const row = DOC.split("\n").find((line) => line.startsWith(`| ${category} |`));
      expect(row).toBeDefined();
      for (const reason of reasons) expect(row).toContain(`\`${reason}\``);
    }
  }, 60_000);

  test("export compliance: standard encryption only", () => {
    expect(config().ios?.config?.usesNonExemptEncryption).toBe(false);
  });
});

describe("permission texts (EN / FR)", () => {
  const en = readStrings(NATIVE_LOCALES.en);
  const fr = readStrings(NATIVE_LOCALES.fr);

  test("English is the Info.plist default and the plugins' texts", () => {
    const cfg = config();
    expect(en.ios).toEqual({
      NSCameraUsageDescription: CAMERA_PURPOSE,
      NSFaceIDUsageDescription: FACE_ID_PURPOSE,
      NSPhotoLibraryUsageDescription: PHOTOS_PURPOSE,
    });
    expect(pluginOptions(cfg, "expo-camera")).toMatchObject({ cameraPermission: CAMERA_PURPOSE });
    expect(pluginOptions(cfg, "expo-image-picker")).toMatchObject({
      photosPermission: PHOTOS_PURPOSE,
      cameraPermission: CAMERA_PURPOSE,
    });
    expect(pluginOptions(cfg, "expo-local-authentication")).toEqual({
      faceIDPermission: FACE_ID_PURPOSE,
    });
  });

  test("French has every key, really translated, with the web glossary terms", () => {
    expect(Object.keys(fr.ios).sort()).toEqual(Object.keys(en.ios).sort());
    for (const key of Object.keys(en.ios)) expect(fr.ios[key]).not.toEqual(en.ios[key]);
    expect(fr.ios.NSCameraUsageDescription).toContain("appareil photo");
    expect(fr.ios.NSCameraUsageDescription).toContain("factures fournisseurs");
    expect(fr.ios.NSPhotoLibraryUsageDescription).toContain("téléverser");
    // Typographic apostrophes, like the web catalogue.
    expect(JSON.stringify(fr)).not.toMatch(/[a-z]'[a-zé]/i);
  });

  test("iOS knows both languages; only the ios section is used (Android has no purpose strings)", () => {
    const cfg = config();
    expect(cfg.locales).toEqual({ en: "./locales/ios/en.json", fr: "./locales/ios/fr.json" });
    expect(cfg.ios?.infoPlist?.CFBundleLocalizations).toEqual(["en", "fr"]);
    expect(Object.keys(en)).toEqual(["ios"]);
    expect(Object.keys(fr)).toEqual(["ios"]);
  });

  test("no microphone anywhere: no feature records audio", () => {
    const cfg = config();
    expect(JSON.stringify([en, fr, cfg.ios?.infoPlist])).not.toMatch(/Microphone/i);
    expect(pluginOptions(cfg, "expo-camera")).toMatchObject({
      microphonePermission: false,
      recordAudioAndroid: false,
    });
    expect(pluginOptions(cfg, "expo-image-picker")).toMatchObject({ microphonePermission: false });
    expect(cfg.android?.blockedPermissions).toContain("android.permission.RECORD_AUDIO");
  });
});
