// Y-01-T20: "/" — where the app opens. Nothing is shown while the session is read from the
// keychain (the splash screen is still up); then:
//   signed out → sign-in · 2FA pending → 2FA · locked → unlock
//   signed in → the organisations: none → "not set up yet"; several and none chosen → chooser;
//   otherwise the Home of the experience shown (owner "/home", employee "/me").
import { Redirect } from "expo-router";
import { ScrollView, View } from "react-native";

import { useSession } from "@/auth";
import { QueryErrorView } from "@/errors";
import { useT } from "@/i18n";
import { usePendingLink } from "@/links/pending";
import { EmptyState, SkeletonList, Text, useTheme } from "@/ui";

import { OrgList } from "./OrgSwitcherSheet";
import { useShell } from "./ShellProvider";

export function ShellGate() {
  const status = useSession((s) => s.status);
  const shell = useShell();
  const pendingLink = usePendingLink((s) => s.path);

  if (status === "restoring") return null;
  if (status === "signedOut") return <Redirect href="/sign-in" />;
  if (status === "needsTwoFactor") return <Redirect href="/two-factor" />;
  if (status === "locked") return <Redirect href="/unlock" />;

  switch (shell.status) {
    case "loading":
      return <ShellLoading />;
    case "error":
      return (
        <QueryErrorView
          testID="organisations-error"
          error={shell.error}
          onRetry={shell.refetch}
          retrying={shell.refetching}
        />
      );
    case "noOrganisations":
      return <NoOrganisationsScreen />;
    case "chooseOrganisation":
      return <OrgChooserScreen />;
    case "ready":
      // A record link that arrived before the app could open it (signed out, locked, starting).
      if (pendingLink) return <Redirect href={pendingLink} />;
      return shell.homeRoute ? <Redirect href={shell.homeRoute} /> : <ShellLoading />;
  }
}

function ShellLoading() {
  const theme = useTheme();
  const t = useT("mobileShell.gate");
  return (
    <View
      testID="shell-loading"
      accessible
      accessibilityLabel={t("loading")}
      style={{ flex: 1, padding: theme.space["4"], backgroundColor: theme.colors.surface.default }}
    >
      <SkeletonList rows={4} />
    </View>
  );
}

/** Several organisations, none chosen yet (first sign-in, or the last one was removed). */
export function OrgChooserScreen() {
  const theme = useTheme();
  const t = useT("mobileShell.gate");
  const { organisations, activeOrg, switchOrg } = useShell();
  return (
    <ScrollView
      testID="org-chooser"
      style={{ backgroundColor: theme.colors.surface.default }}
      contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
      contentInsetAdjustmentBehavior="automatic"
    >
      <Text variant="title" accessibilityRole="header">
        {t("chooseTitle")}
      </Text>
      <Text tone="muted">{t("chooseBody")}</Text>
      <OrgList
        organisations={organisations}
        activeOrgId={activeOrg?.id ?? null}
        onSelect={(org) => switchOrg(org)}
      />
    </ScrollView>
  );
}

/**
 * Signed in, member of no organisation yet (an invited employee whose employer hasn't finished
 * setting them up, an owner who hasn't created one on the web): explain, offer Check again and
 * Sign out — never a blank screen.
 */
export function NoOrganisationsScreen() {
  const theme = useTheme();
  const t = useT("mobileShell.gate");
  const email = useSession((s) => s.email) ?? "";
  const signOut = useSession((s) => s.signOut);
  const { refetch, refetching } = useShell();
  return (
    <ScrollView
      testID="no-organisations"
      style={{ backgroundColor: theme.colors.surface.default }}
      contentContainerStyle={{ flexGrow: 1, justifyContent: "center", padding: theme.space["4"] }}
    >
      <EmptyState
        icon="info"
        title={t("noOrganisationsTitle")}
        body={t("noOrganisationsBody", { email })}
        action={{ label: t("checkAgain"), onPress: refetch }}
        secondaryAction={{ label: t("signOut"), onPress: () => void signOut("user") }}
      />
      {refetching ? (
        <Text tone="muted" align="center" accessibilityLiveRegion="polite">
          {t("checking")}
        </Text>
      ) : null}
    </ScrollView>
  );
}
