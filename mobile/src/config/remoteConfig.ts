/**
 * Y-01-T31: remote config — `GET /api/v1/mobile/config` (U-06 feature flags, minimum supported app
 * version per platform, support URLs). Contract (backend agent, Phase 7):
 *
 *   { "min_supported_version": { "ios": "1.0.0", "android": "1.0.0" },
 *     "flags": { "<flag>": true },
 *     "urls": { "support": "…", "privacy": "…", "status": "…" } }
 *
 * `parseRemoteConfig` is the ONE place that reads the response: it is tolerant (camelCase keys,
 * a `data` envelope, a single version string for both platforms, flags as booleans / "true" /
 * 0|1 / [{key, enabled}], unknown fields ignored, bad values dropped) so the app never crashes on
 * a response it doesn't expect — align it here when the backend contract settles.
 */
import { Platform } from "react-native";

import type { KeyValueStore } from "./storage";

export type MobilePlatform = "ios" | "android";

export interface RemoteConfig {
  /** Minimum supported app version per platform; null = no minimum. */
  minSupportedVersion: Record<MobilePlatform, string | null>;
  /** Feature flags / kill-switches. A flag that is absent is ON (see isFeatureEnabled). */
  flags: Readonly<Record<string, boolean>>;
  /** support, privacy, status, and optional app_store / play_store overrides. */
  urls: Readonly<Record<string, string>>;
}

export const DEFAULT_REMOTE_CONFIG: RemoteConfig = {
  minSupportedVersion: { ios: null, android: null },
  flags: {},
  urls: {},
};

export const REMOTE_CONFIG_PATH = "/api/v1/mobile/config";

type Body = Record<string, unknown>;

function isRecord(value: unknown): value is Body {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function pick(record: Body, ...keys: string[]): unknown {
  for (const key of keys) if (record[key] !== undefined) return record[key];
  return undefined;
}

function version(value: unknown): string | null {
  if (typeof value !== "string" && typeof value !== "number") return null;
  const text = String(value).trim();
  return parseVersion(text) ? text : null;
}

function flag(value: unknown): boolean | null {
  if (typeof value === "boolean") return value;
  if (value === 1 || value === "1" || value === "true" || value === "on") return true;
  if (value === 0 || value === "0" || value === "false" || value === "off") return false;
  if (isRecord(value)) return flag(pick(value, "enabled", "value", "on"));
  return null;
}

const URL_SCHEMES = /^(https:|http:|itms-apps:|market:|mailto:)/i;

/** The response body → RemoteConfig. Never throws. */
export function parseRemoteConfig(raw: unknown): RemoteConfig {
  const body = isRecord(raw) && isRecord(raw.data) ? raw.data : raw;
  if (!isRecord(body)) return DEFAULT_REMOTE_CONFIG;

  const minRaw = pick(body, "min_supported_version", "minSupportedVersion", "min_version");
  const minSupportedVersion: Record<MobilePlatform, string | null> = { ios: null, android: null };
  if (isRecord(minRaw)) {
    minSupportedVersion.ios = version(minRaw.ios);
    minSupportedVersion.android = version(minRaw.android);
  } else {
    minSupportedVersion.ios = minSupportedVersion.android = version(minRaw);
  }

  const flags: Record<string, boolean> = {};
  const flagsRaw = pick(body, "flags", "features", "feature_flags");
  if (isRecord(flagsRaw)) {
    for (const [key, value] of Object.entries(flagsRaw)) {
      const on = flag(value);
      if (on !== null) flags[key] = on;
    }
  } else if (Array.isArray(flagsRaw)) {
    for (const entry of flagsRaw) {
      if (!isRecord(entry)) continue;
      const key = pick(entry, "key", "flag", "name");
      const on = flag(entry);
      if (typeof key === "string" && on !== null) flags[key] = on;
    }
  }

  const urls: Record<string, string> = {};
  const urlsRaw = pick(body, "urls", "links");
  if (isRecord(urlsRaw)) {
    for (const [key, value] of Object.entries(urlsRaw)) {
      if (typeof value === "string" && URL_SCHEMES.test(value.trim())) urls[key] = value.trim();
    }
  }

  return { minSupportedVersion, flags, urls };
}

interface ParsedVersion {
  numbers: number[];
  prerelease: string | null;
}

function parseVersion(text: string): ParsedVersion | null {
  const match = /^v?(\d+(?:\.\d+){0,3})(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$/.exec(
    text.trim(),
  );
  if (!match?.[1]) return null;
  return { numbers: match[1].split(".").map(Number), prerelease: match[2] ?? null };
}

/**
 * Semantic version order: -1, 0 or 1; null when either is not a version. Missing parts count as
 * 0 ("1.2" = "1.2.0"); a pre-release is lower than its release ("1.2.0-beta.1" < "1.2.0").
 */
export function compareVersions(a: string, b: string): -1 | 0 | 1 | null {
  const left = parseVersion(a);
  const right = parseVersion(b);
  if (!left || !right) return null;
  const length = Math.max(left.numbers.length, right.numbers.length);
  for (let i = 0; i < length; i += 1) {
    const x = left.numbers[i] ?? 0;
    const y = right.numbers[i] ?? 0;
    if (x !== y) return x < y ? -1 : 1;
  }
  if (left.prerelease === right.prerelease) return 0;
  if (left.prerelease === null) return 1;
  if (right.prerelease === null) return -1;
  return left.prerelease < right.prerelease ? -1 : 1;
}

/** The running app must be updated: its version is below the platform's minimum. */
export function isUpdateRequired(
  config: RemoteConfig,
  appVersion: string | null,
  platform: string = Platform.OS,
): boolean {
  if (platform !== "ios" && platform !== "android") return false;
  const minimum = config.minSupportedVersion[platform];
  if (!minimum || !appVersion) return false;
  return compareVersions(appVersion, minimum) === -1;
}

/** Kill-switch semantics: a feature is on unless the config says `false`. */
export function isFeatureEnabled(config: RemoteConfig, flagName: string): boolean {
  return config.flags[flagName] !== false;
}

export interface StoreLinks {
  /** Opened first. */
  primary: string;
  /** Opened when the primary can't be (no store app, e.g. a de-Googled Android). */
  fallback: string | null;
}

/**
 * Where "Update" goes. iOS: `urls.app_store` → the App Store id (EXPO_PUBLIC_APP_STORE_ID) →
 * an App Store search for Numo9. Android: `urls.play_store` → the Play Store app → the web page.
 */
export function storeLinks(
  platform: string,
  applicationId: string,
  config: RemoteConfig = DEFAULT_REMOTE_CONFIG,
  appStoreId: string | undefined = process.env.EXPO_PUBLIC_APP_STORE_ID,
): StoreLinks {
  const web = `https://play.google.com/store/apps/details?id=${encodeURIComponent(applicationId)}`;
  if (platform === "android") {
    const custom = config.urls.play_store ?? config.urls.android_store;
    return custom
      ? { primary: custom, fallback: web }
      : { primary: `market://details?id=${encodeURIComponent(applicationId)}`, fallback: web };
  }
  const custom = config.urls.app_store ?? config.urls.ios_store;
  if (custom) return { primary: custom, fallback: null };
  if (appStoreId && /^\d+$/.test(appStoreId)) {
    return {
      primary: `itms-apps://apps.apple.com/app/id${appStoreId}`,
      fallback: `https://apps.apple.com/app/id${appStoreId}`,
    };
  }
  return {
    primary:
      "itms-apps://search.itunes.apple.com/WebObjects/MZSearch.woa/wa/search?media=software&term=Numo9",
    fallback: null,
  };
}

export interface FetchRemoteConfigOptions {
  baseUrl: string;
  /** `X-Client` (numo9-mobile/<version> (<platform>)) — the backend may vary flags by version. */
  clientHeader?: string;
  locale?: string;
  fetch?: typeof fetch;
  signal?: AbortSignal;
}

/** GET the config (no auth: it is needed before sign-in). Throws on HTTP or network errors. */
export async function fetchRemoteConfig({
  baseUrl,
  clientHeader,
  locale,
  fetch: fetchImpl = fetch,
  signal,
}: FetchRemoteConfigOptions): Promise<RemoteConfig> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (clientHeader) headers["X-Client"] = clientHeader;
  if (locale) headers["Accept-Language"] = locale;
  const response = await fetchImpl(`${baseUrl.replace(/\/+$/, "")}${REMOTE_CONFIG_PATH}`, {
    headers,
    signal,
  });
  if (!response.ok) throw new Error(`remote config: HTTP ${response.status}`);
  return parseRemoteConfig(await response.json());
}

/** Persistence for the last good config (instant start, kill-switches apply before the fetch). */
export type RemoteConfigStorage = KeyValueStore;

export const REMOTE_CONFIG_STORAGE_KEY = "remote-config.v1";

export interface CachedRemoteConfig {
  config: RemoteConfig;
  fetchedAt: number;
}

export function readCachedConfig(storage: RemoteConfigStorage): CachedRemoteConfig | null {
  try {
    const text = storage.getString(REMOTE_CONFIG_STORAGE_KEY);
    if (!text) return null;
    const parsed: unknown = JSON.parse(text);
    if (!isRecord(parsed) || typeof parsed.fetchedAt !== "number") return null;
    // Re-parse: a cache written by an older app version is read with today's rules.
    return {
      config: parseRemoteConfig({
        min_supported_version: isRecord(parsed.config)
          ? parsed.config.minSupportedVersion
          : undefined,
        flags: isRecord(parsed.config) ? parsed.config.flags : undefined,
        urls: isRecord(parsed.config) ? parsed.config.urls : undefined,
      }),
      fetchedAt: parsed.fetchedAt,
    };
  } catch {
    return null;
  }
}

export function writeCachedConfig(storage: RemoteConfigStorage, value: CachedRemoteConfig): void {
  try {
    storage.set(REMOTE_CONFIG_STORAGE_KEY, JSON.stringify(value));
  } catch {
    // A full or unavailable store only costs the instant start.
  }
}
