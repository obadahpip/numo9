/**
 * Y-01-T02: Expo app config. One role-aware app per store (ADR-005); the bundle id follows
 * APP_VARIANT so a dev client, a preview build and the store build can sit side by side.
 */
import type { ConfigContext, ExpoConfig } from "expo/config";

export type AppVariant = "development" | "preview" | "production";

export const BUNDLE_IDS: Record<AppVariant, string> = {
  development: "ca.numo9.app.dev",
  preview: "ca.numo9.app.preview",
  production: "ca.numo9.app",
};

const NAMES: Record<AppVariant, string> = {
  development: "Numo9 (Dev)",
  preview: "Numo9 (Preview)",
  production: "Numo9",
};

export function appVariant(value: string | undefined): AppVariant {
  return value === "development" || value === "preview" ? value : "production";
}

export default ({ config }: ConfigContext): ExpoConfig => {
  const variant = appVariant(process.env.APP_VARIANT);
  const bundleId = BUNDLE_IDS[variant];
  return {
    ...config,
    name: NAMES[variant],
    slug: "numo9",
    scheme: "numo9",
    version: "1.0.0",
    orientation: "default",
    userInterfaceStyle: "automatic",
    ios: {
      bundleIdentifier: bundleId,
      supportsTablet: true,
    },
    android: {
      package: bundleId,
    },
    plugins: ["expo-router"],
    experiments: { typedRoutes: true },
    extra: {
      variant,
      apiBaseUrl: process.env.EXPO_PUBLIC_API_BASE_URL ?? null,
    },
  };
};
