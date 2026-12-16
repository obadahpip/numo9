/**
 * Y-01-T29: app-switcher privacy. While the app is not active (iOS `inactive` when the switcher
 * opens, `background` on both platforms) a cover hides the screen: a blur with the brand mark on
 * iOS, an opaque brand cover on Android (the blur is unreliable there). On iOS the native
 * `enableAppSwitcherProtectionAsync` (expo-screen-capture) also blurs the system snapshot, which
 * is taken before JavaScript can draw. On Android the recents preview is blanked by FLAG_SECURE
 * on screens that call `useScreenCaptureBlock()`.
 *
 *   <PrivacyShield>{app}</PrivacyShield>     // outermost visual layer, inside ThemeProvider
 */
import { BlurView } from "expo-blur";
import * as ScreenCapture from "expo-screen-capture";
import { useEffect, useState, type ReactNode } from "react";
import { AppState, Platform, StyleSheet, View, type AppStateStatus } from "react-native";

import { useT } from "@/i18n";
import { Text, useTheme } from "@/theme";

export interface PrivacyShieldProps {
  children: ReactNode;
  /** iOS: also enable the native snapshot blur (default true). */
  nativeProtection?: boolean;
  /** Platform override (tests). */
  platform?: string;
}

/** The app is covered whenever it is not in the foreground. */
export function useAppCovered(): boolean {
  const [state, setState] = useState<AppStateStatus>(
    () => (AppState.currentState as AppStateStatus | null) ?? "active",
  );
  useEffect(() => {
    const subscription = AppState.addEventListener("change", setState);
    return () => subscription.remove();
  }, []);
  return state === "background" || state === "inactive";
}

export function PrivacyShield({
  children,
  nativeProtection = true,
  platform = Platform.OS,
}: PrivacyShieldProps) {
  const theme = useTheme();
  const covered = useAppCovered();
  const t = useT("mobilePlatform.privacy");

  useEffect(() => {
    if (platform !== "ios" || !nativeProtection) return;
    void ScreenCapture.enableAppSwitcherProtectionAsync(0.9).catch(() => undefined);
    return () => void ScreenCapture.disableAppSwitcherProtectionAsync().catch(() => undefined);
  }, [platform, nativeProtection]);

  const mark = (
    <View style={styles.center}>
      <Text variant="title">{t("coverTitle")}</Text>
    </View>
  );

  return (
    <View style={styles.fill}>
      {children}
      {covered ? (
        <View
          testID="privacy-shield"
          style={StyleSheet.absoluteFill}
          accessibilityElementsHidden
          importantForAccessibility="no-hide-descendants"
          pointerEvents="none"
        >
          {platform === "ios" ? (
            <BlurView intensity={100} tint="systemMaterial" style={StyleSheet.absoluteFill}>
              {mark}
            </BlurView>
          ) : (
            <View
              style={[StyleSheet.absoluteFill, { backgroundColor: theme.colors.surface.default }]}
            >
              {mark}
            </View>
          )}
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  center: { flex: 1, alignItems: "center", justifyContent: "center" },
});
