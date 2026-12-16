/**
 * Y-01-T31: the forced-update screen — shown instead of the app when its version is below the
 * minimum the server supports. Names the cause and the fix, links to the store for this platform
 * (App Store / Google Play), and offers support. Nothing else of the app is reachable.
 */
import * as Application from "expo-application";
import type { ReactNode } from "react";
import { Linking, ScrollView, View } from "react-native";

import { useT } from "@/i18n";
import { Button, Icon, Text, useTheme } from "@/ui";

import { useRemoteConfig } from "./RemoteConfigProvider";
import { storeLinks } from "./remoteConfig";

export interface ForcedUpdateScreenProps {
  /** Override how links open (tests). Default Linking.openURL with the fallback link. */
  onOpenUrl?: (url: string) => void;
  /** Store app id; default the running bundle id. */
  applicationId?: string;
}

async function openWithFallback(primary: string, fallback: string | null): Promise<void> {
  try {
    await Linking.openURL(primary);
  } catch {
    if (fallback) await Linking.openURL(fallback).catch(() => undefined);
  }
}

export function ForcedUpdateScreen({ onOpenUrl, applicationId }: ForcedUpdateScreenProps) {
  const theme = useTheme();
  const t = useT("mobilePlatform.forcedUpdate");
  const { config, appVersion, platform, refresh, status } = useRemoteConfig();
  const store = storeLinks(
    platform,
    applicationId ?? Application.applicationId ?? "ca.numo9.app",
    config,
  );
  const required =
    platform === "ios" || platform === "android" ? config.minSupportedVersion[platform] : null;
  const support = config.urls.support;
  const open = (url: string, fallback: string | null = null) =>
    onOpenUrl ? onOpenUrl(url) : void openWithFallback(url, fallback);

  return (
    <ScrollView
      testID="forced-update"
      contentContainerStyle={{
        flexGrow: 1,
        justifyContent: "center",
        gap: theme.space["4"],
        padding: theme.space["6"],
        backgroundColor: theme.colors.surface.default,
      }}
    >
      <View style={{ alignItems: "center", gap: theme.space["3"] }}>
        <Icon name="refresh" size={40} color={theme.colors.text.default} />
        <Text variant="title" align="center" accessibilityRole="header">
          {t("title")}
        </Text>
        <Text align="center">{t("body")}</Text>
        {appVersion && required ? (
          <Text tone="muted" align="center">
            {t("versions", { current: appVersion, required })}
          </Text>
        ) : null}
      </View>
      <Button
        label={t("update", { platform })}
        icon="external"
        accessibilityHint={t("updateHint", { platform })}
        onPress={() => open(store.primary, store.fallback)}
        testID="forced-update-store"
      />
      <Button
        label={t("checkAgain")}
        variant="secondary"
        loading={status === "loading"}
        onPress={() => void refresh()}
      />
      {support ? (
        <Button label={t("support")} variant="ghost" onPress={() => open(support)} />
      ) : null}
    </ScrollView>
  );
}

/** Renders the app, or the forced-update screen when this version is no longer supported. */
export function ForcedUpdateGate({
  children,
  ...screenProps
}: ForcedUpdateScreenProps & { children: ReactNode }) {
  const { updateRequired } = useRemoteConfig();
  return updateRequired ? <ForcedUpdateScreen {...screenProps} /> : <>{children}</>;
}
