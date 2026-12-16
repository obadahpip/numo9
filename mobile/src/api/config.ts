// Y-01-T12: API base URL per environment and the `X-Client` value.
import * as Application from "expo-application";
import Constants from "expo-constants";
import { Platform } from "react-native";

/**
 * Defaults when no URL was given at build time. Override with EXPO_PUBLIC_API_BASE_URL (inlined
 * by Metro; app.config.ts also copies it into `extra.apiBaseUrl` for EAS builds).
 */
export const DEFAULT_API_BASE_URLS = {
  development: "http://localhost:8000",
  preview: "https://staging.numo9.ca",
  production: "https://app.numo9.ca",
} as const;

type Variant = keyof typeof DEFAULT_API_BASE_URLS;

interface Extra {
  variant?: unknown;
  apiBaseUrl?: unknown;
}

function nonEmpty(value: unknown): string | null {
  return typeof value === "string" && value.trim() !== "" ? value.trim() : null;
}

/** Base URL of the API (no trailing slash): env → app config `extra` → variant default. */
export function resolveApiBaseUrl(
  env: string | undefined = process.env.EXPO_PUBLIC_API_BASE_URL,
  extra: Extra | undefined = Constants.expoConfig?.extra as Extra | undefined,
): string {
  const variant: Variant =
    extra?.variant === "development" || extra?.variant === "preview" ? extra.variant : "production";
  const url = nonEmpty(env) ?? nonEmpty(extra?.apiBaseUrl) ?? DEFAULT_API_BASE_URLS[variant];
  return url.replace(/\/+$/, "");
}

/** `numo9-mobile/<version> (<platform>)`, e.g. `numo9-mobile/1.0.0 (ios 18.2)`. */
export function clientHeaderValue(
  version: string | null = Application.nativeApplicationVersion ??
    Constants.expoConfig?.version ??
    null,
  platform: string = `${Platform.OS} ${String(Platform.Version)}`,
): string {
  return `numo9-mobile/${version ?? "0.0.0"} (${platform})`;
}
