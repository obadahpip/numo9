// Y-02-T44: Settings (More ▸ Settings, also from the organisation sheet) — language, app lock
// (biometric timeout), Privacy mode, notification types (Y-02-T42 preferences), amounts on the
// lock screen, help (support, privacy — Y-04-T25), sign out, sign out of every device, and the
// account-deletion request (store requirement, Y-04-T08). Nothing here is organisation data: the
// language, lock-screen amounts and devices belong to the person.
import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { useState, type ReactNode } from "react";
import { ScrollView, View } from "react-native";

import { useSession } from "@/auth";
import { useRemoteConfig } from "@/config";
import { AppLockSettings } from "@/features/auth";
import { apiLocale, useI18n, useT, type MobileLocale } from "@/i18n";
import { PrivacyModeSwitch } from "@/privacy";
import { meQueryKey, useApi, useShellPrefs } from "@/shell";
import {
  Button,
  Card,
  ConfirmSheet,
  ListRow,
  SegmentedFilter,
  Text,
  useSnackbar,
  useTheme,
} from "@/ui";

import { patchProfileLocale, signOutOtherDevices } from "./api";
import { LockScreenAmounts } from "./LockScreenAmounts";
import { openHelp, privacyUrl, supportUrl } from "./links";

export function SettingsScreen() {
  const theme = useTheme();
  const t = useT("mobileSettings.settings");
  const router = useRouter();
  const { config } = useRemoteConfig();
  return (
    <ScrollView
      testID="settings"
      style={{ flex: 1, backgroundColor: theme.colors.surface.subtle }}
      contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["5"] }}
    >
      <Section title={t("languageTitle")}>
        <LanguageSetting />
      </Section>
      <Section title={t("securityTitle")}>
        <AppLockSettings />
      </Section>
      <Section title={t("privacyTitle")}>
        <PrivacyModeSwitch testID="settings-privacy-mode" />
        <LockScreenAmounts />
      </Section>
      <Section title={t("notificationsTitle")} padded={false}>
        <ListRow
          testID="settings-notifications"
          title={t("notifications")}
          subtitle={t("notificationsHint")}
          leadingIcon="bell"
          showChevron
          onPress={() => router.push("/settings/notifications")}
        />
      </Section>
      <Section title={t("helpTitle")} padded={false}>
        <ListRow
          testID="settings-support"
          title={t("support")}
          subtitle={t("supportHint")}
          leadingIcon="info"
          accessibilityHint={t("opensBrowser")}
          onPress={() => openHelp(supportUrl(config.urls))}
        />
        <ListRow
          testID="settings-privacy-policy"
          title={t("privacyPolicy")}
          leadingIcon="document"
          accessibilityHint={t("opensBrowser")}
          onPress={() => openHelp(privacyUrl(config.urls))}
        />
      </Section>
      <Section title={t("accountTitle")}>
        <SignOutButtons />
        <Button
          testID="settings-delete-account"
          label={t("deleteAccount")}
          variant="ghost"
          accessibilityHint={t("deleteAccountHint")}
          onPress={() => router.push("/settings/delete-account")}
        />
      </Section>
    </ScrollView>
  );
}

function Section({
  title,
  children,
  padded = true,
}: {
  title: string;
  children: ReactNode;
  padded?: boolean;
}) {
  const theme = useTheme();
  return (
    <View style={{ gap: theme.space["2"] }}>
      <Text variant="subheading" accessibilityRole="header">
        {title}
      </Text>
      <Card padded={padded}>
        <View style={{ gap: padded ? theme.space["3"] : 0 }}>{children}</View>
      </Card>
    </View>
  );
}

/** English / Français: switches at once, then saves the profile language (web, emails). */
function LanguageSetting() {
  const t = useT("mobileSettings.settings");
  const { locale, setLanguage } = useI18n();
  const api = useApi();
  const client = useQueryClient();
  const snackbar = useSnackbar();
  const change = async (next: MobileLocale) => {
    if (next === locale) return;
    await setLanguage(next);
    const profile = apiLocale(next);
    useShellPrefs.getState().setProfileLocale(profile);
    try {
      const me = await patchProfileLocale(api, profile);
      client.setQueryData(meQueryKey(), me);
    } catch {
      snackbar.show({ message: t("languageNotSaved") });
    }
  };
  return (
    <View style={{ gap: 8 }}>
      <SegmentedFilter<MobileLocale>
        testID="settings-language"
        accessibilityLabel={t("language")}
        options={[
          { value: "en-CA", label: "English" },
          { value: "fr-CA", label: "Français" },
        ]}
        value={locale}
        onChange={(next) => void change(next)}
      />
      <Text variant="caption" tone="muted">
        {t("languageHint")}
      </Text>
    </View>
  );
}

function SignOutButtons() {
  const theme = useTheme();
  const t = useT("mobileSettings.settings");
  const api = useApi();
  const signOut = useSession((s) => s.signOut);
  const [confirm, setConfirm] = useState<"one" | "all" | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      if (confirm === "all") await signOutOtherDevices(api);
      setConfirm(null);
      // Revokes this device on the server, clears the keychain, then the sign-out hooks purge
      // the query cache (memory + disk), the send queue, the active organisation and recents.
      await signOut("user");
    } catch {
      setError(t("signOutAllFailed"));
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={{ gap: theme.space["2"] }}>
      <Button
        testID="settings-sign-out"
        label={t("signOut")}
        variant="secondary"
        onPress={() => setConfirm("one")}
      />
      <Button
        testID="settings-sign-out-all"
        label={t("signOutAll")}
        variant="secondary"
        accessibilityHint={t("signOutAllHint")}
        onPress={() => setConfirm("all")}
      />
      <ConfirmSheet
        testID="settings-sign-out-confirm"
        visible={confirm !== null}
        title={confirm === "all" ? t("signOutAllTitle") : t("signOutTitle")}
        message={confirm === "all" ? t("signOutAllBody") : t("signOutBody")}
        rows={[]}
        confirmLabel={confirm === "all" ? t("signOutAll") : t("signOut")}
        destructive={confirm === "all"}
        loading={busy}
        onCancel={() => {
          setConfirm(null);
          setError(null);
        }}
        onConfirm={() => void run()}
      >
        {error ? (
          <Text tone="danger" testID="settings-sign-out-error" accessibilityLiveRegion="polite">
            {error}
          </Text>
        ) : null}
      </ConfirmSheet>
    </View>
  );
}
