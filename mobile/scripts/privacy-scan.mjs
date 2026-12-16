#!/usr/bin/env node
/**
 * privacy-scan (Y-04-T07) — checks the app's iOS privacy manifest against the native code that is
 * linked into the app.
 *
 *   node scripts/privacy-scan.mjs            # report; exit 1 when app.config.ts misses a category/reason
 *   node scripts/privacy-scan.mjs --json     # machine-readable (used by src/__tests__/privacy.test.ts)
 *
 * The native modules are the ones prebuild links: Expo modules (`expo-modules-autolinking resolve`)
 * and React Native community modules (`expo-modules-autolinking react-native-config`), plus React
 * Native itself. For each one it reads
 *   - its own `PrivacyInfo.xcprivacy` (the reasons the library's authors declare), and
 *   - its iOS sources, searching for the required-reason APIs Apple lists (UserDefaults, file
 *     timestamps, system boot time, disk space, active keyboards),
 * and compares them with `ios.privacyManifests.NSPrivacyAccessedAPITypes` of app.config.ts.
 * Pods that come from CocoaPods rather than node_modules (Sentry Cocoa, MMKVCore) are not here:
 * React Native's manifest aggregation adds their declared reasons at `pod install` (EAS build log
 * line "[Privacy Manifest Aggregation]").
 *
 * Re-run after every Expo SDK upgrade or new native dependency (docs/mobile/privacy-declarations.md).
 */
import { execFileSync } from "node:child_process";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { basename, dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const MOBILE = join(dirname(fileURLToPath(import.meta.url)), "..");
const AUTOLINKING = join(MOBILE, "node_modules", ".bin", "expo-modules-autolinking");

/** Apple's required-reason API categories and the symbols that reveal them in source. */
export const API_PATTERNS = {
  UserDefaults: /\bNSUserDefaults\b|\bUserDefaults\b/,
  FileTimestamp:
    /NSFileCreationDate|NSFileModificationDate|\bcreationDate\b|\bmodificationDate\b|ContentModificationDateKey|CreationDateKey|contentModificationDate|\bgetattrlist\b|\bfstat\(|\blstat\(|[^\w]stat\(/,
  SystemBootTime: /systemUptime|mach_absolute_time|kern\.boottime|KERN_BOOTTIME/,
  DiskSpace:
    /NSFileSystemFreeSize|NSFileSystemSize|[vV]olumeAvailableCapacity|VolumeTotalCapacity|\bstatfs\(|\bstatvfs\(/,
  ActiveKeyboards: /activeInputModes/,
};

const SKIP_DIRS = new Set([
  "node_modules",
  "android",
  "__tests__",
  "Tests",
  "tests",
  "example",
  "build",
  "lib",
  "src",
  "web",
  "jest",
  // expo-sharing's share-extension template: not added (no share-extension plugin configured).
  "template-files",
]);
const SOURCE = /\.(m|mm|swift|h|c|cc|cpp|hpp)$/;

function autolinking(args) {
  return JSON.parse(execFileSync(AUTOLINKING, args, { cwd: MOBILE, encoding: "utf8" }));
}

/** Package name → package root of every native iOS module linked into the app. */
export function nativeModules() {
  const roots = new Map();
  for (const mod of autolinking(["resolve", "--platform", "apple", "--json"]).modules) {
    for (const pod of mod.pods ?? []) {
      const dir = pod.podspecDir;
      roots.set(mod.packageName, /\/(ios|apple)$/.test(dir) ? dirname(dir) : dir);
    }
  }
  const community = autolinking(["react-native-config", "--platform", "ios", "--json"]);
  for (const [name, dep] of Object.entries(community.dependencies)) {
    if (dep.platforms?.ios && !roots.has(name)) roots.set(name, dep.root);
  }
  roots.set("react-native", join(MOBILE, "node_modules", "react-native"));
  return roots;
}

/** Minimal reader for the xcprivacy plists the libraries ship (XML plist, no nesting tricks). */
export function readManifestReasons(xml) {
  const out = {};
  const entries = xml.split("<key>NSPrivacyAccessedAPIType</key>").slice(1);
  for (const entry of entries) {
    const type = /<string>NSPrivacyAccessedAPICategory(\w+)<\/string>/.exec(entry)?.[1];
    const reasons = /<key>NSPrivacyAccessedAPITypeReasons<\/key>\s*<array>([\s\S]*?)<\/array>/.exec(
      entry,
    )?.[1];
    if (!type || !reasons) continue;
    const set = (out[type] ??= new Set());
    for (const m of reasons.matchAll(/<string>([^<]+)<\/string>/g)) set.add(m[1].trim());
  }
  return out;
}

function walk(root, visit) {
  let names;
  try {
    names = readdirSync(root);
  } catch {
    return;
  }
  for (const name of names) {
    const path = join(root, name);
    let stat;
    try {
      stat = statSync(path);
    } catch {
      continue;
    }
    if (stat.isDirectory()) {
      if (!SKIP_DIRS.has(name)) walk(path, visit);
    } else visit(path);
  }
}

export function scanModule(root) {
  const declared = {};
  const used = {};
  walk(root, (path) => {
    if (basename(path) === "PrivacyInfo.xcprivacy") {
      for (const [type, reasons] of Object.entries(
        readManifestReasons(readFileSync(path, "utf8")),
      )) {
        const set = (declared[type] ??= new Set());
        for (const r of reasons) set.add(r);
      }
    } else if (SOURCE.test(path)) {
      const text = readFileSync(path, "utf8");
      for (const [type, pattern] of Object.entries(API_PATTERNS)) {
        const m = pattern.exec(text);
        if (m) (used[type] ??= []).push(`${relative(root, path)} (${m[0].trim()})`);
      }
    }
  });
  return { declared, used };
}

/** The app's declared categories → reasons, from app.config.ts (via `expo config`). */
export function appDeclarations() {
  const cfg = JSON.parse(
    execFileSync(
      join(MOBILE, "node_modules", ".bin", "expo"),
      ["config", "--json", "--type", "public"],
      {
        cwd: MOBILE,
        encoding: "utf8",
        env: {
          ...process.env,
          APP_VARIANT: "production",
          EXPO_OFFLINE: "1",
          EXPO_NO_TELEMETRY: "1",
        },
      },
    ),
  );
  const out = {};
  for (const e of cfg.ios?.privacyManifests?.NSPrivacyAccessedAPITypes ?? []) {
    out[e.NSPrivacyAccessedAPIType.replace("NSPrivacyAccessedAPICategory", "")] = new Set(
      e.NSPrivacyAccessedAPITypeReasons,
    );
  }
  return out;
}

export function scan() {
  const modules = [];
  for (const [name, root] of [...nativeModules()].sort(([a], [b]) => a.localeCompare(b))) {
    if (!existsSync(root)) continue;
    const { declared, used } = scanModule(root);
    if (Object.keys(declared).length || Object.keys(used).length) {
      modules.push({
        name,
        declared: Object.fromEntries(Object.entries(declared).map(([k, v]) => [k, [...v].sort()])),
        used: Object.fromEntries(Object.entries(used).map(([k, v]) => [k, v.slice(0, 5)])),
      });
    }
  }
  const app = appDeclarations();
  const problems = [];
  for (const mod of modules) {
    for (const [type, reasons] of Object.entries(mod.declared)) {
      for (const reason of reasons) {
        if (!app[type]?.has(reason)) {
          problems.push(`${mod.name} declares ${type} ${reason}; app.config.ts does not`);
        }
      }
    }
    for (const type of Object.keys(mod.used)) {
      if (!app[type])
        problems.push(`${mod.name} uses ${type} APIs; app.config.ts declares no reason`);
    }
  }
  return {
    modules,
    app: Object.fromEntries(Object.entries(app).map(([k, v]) => [k, [...v].sort()])),
    problems,
  };
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const result = scan();
  if (process.argv.includes("--json")) {
    process.stdout.write(`${JSON.stringify(result, null, 2)}\n`);
  } else {
    for (const mod of result.modules) {
      console.log(mod.name);
      for (const [type, reasons] of Object.entries(mod.declared)) {
        console.log(`  declares ${type}: ${reasons.join(", ")}`);
      }
      for (const [type, where] of Object.entries(mod.used))
        console.log(`  uses     ${type}: ${where[0]}`);
    }
    console.log("\napp.config.ts:");
    for (const [type, reasons] of Object.entries(result.app))
      console.log(`  ${type}: ${reasons.join(", ")}`);
    if (result.problems.length) {
      console.error(`\n${result.problems.length} problem(s):\n  ${result.problems.join("\n  ")}`);
    } else console.log("\nprivacy manifest covers every required-reason API used: OK");
  }
  process.exitCode = result.problems.length ? 1 : 0;
}
