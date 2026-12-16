// Y-01-T28: "/org/<org>/<kind>/<id>" — where every record link lands (push tap, email, Needs-you).
//
// - The record's organisation is the active one → its screen opens (replacing this route).
// - Another organisation of the person's → "Switch to <Org>?" (ConfirmSheet) before anything of
//   it is shown; Cancel goes back to Home of the current organisation.
// - Not one of the person's organisations → "Not found in this organisation" (never data: the API
//   answers 404 for other tenants anyway).
// - A pay stub / slip / leave link opens in the employee experience when the person has it.
import { Redirect, useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { View } from "react-native";

import { NotFoundScreen, RouteNotFoundScreen } from "@/errors";
import { useShell } from "@/features/shell/ShellProvider";
import { useT } from "@/i18n";
import { ConfirmSheet, SkeletonList, useTheme } from "@/ui";

import { isLinkId, isLinkKind, linkExperience, recordRoute } from "./parse";
import { clearPendingLink } from "./pending";

export function LinkScreen() {
  const theme = useTheme();
  const t = useT("mobileShell.links");
  const router = useRouter();
  const shell = useShell();
  const params = useLocalSearchParams<{
    orgId?: string;
    kind?: string;
    id?: string;
    revision?: string;
  }>();
  const { orgId, kind, id } = params;
  // Y-02-T15: an invoice link naming a revision keeps it (the screen shows "Updated to 101-2").
  const revision =
    typeof params.revision === "string" && /^\d{1,4}$/.test(params.revision)
      ? Number(params.revision)
      : undefined;
  const [declined, setDeclined] = useState(false);

  useEffect(() => clearPendingLink(), []);

  // A record of the other experience of the same organisation: show that experience behind it.
  const sameOrg = !!shell.activeOrg && shell.activeOrg.id === orgId;
  const wantedExperience = isLinkKind(kind) ? linkExperience(kind) : null;
  const switchExperience =
    sameOrg &&
    wantedExperience !== null &&
    shell.experiences.includes(wantedExperience) &&
    shell.experience !== wantedExperience;
  useEffect(() => {
    if (switchExperience && wantedExperience) shell.setExperience(wantedExperience);
  }, [switchExperience, wantedExperience, shell]);

  if (!isLinkId(orgId) || !isLinkKind(kind) || !isLinkId(id)) {
    return <RouteNotFoundScreen onHome={() => router.replace("/")} />;
  }
  if (shell.status === "loading") {
    return (
      <View testID="link-loading" style={{ flex: 1, padding: theme.space["4"] }}>
        <SkeletonList rows={3} />
      </View>
    );
  }
  const target = shell.organisations.find((o) => o.id === orgId);
  if (!target) {
    return (
      <View style={{ flex: 1, justifyContent: "center", padding: theme.space["4"] }}>
        <NotFoundScreen onBack={() => router.replace("/")} />
      </View>
    );
  }

  const route = recordRoute(kind, id, revision);
  const wanted = linkExperience(kind);

  if (sameOrg) return switchExperience ? null : <Redirect href={route} />;

  const confirm = () => {
    shell.switchOrg(target, wanted);
    router.replace(route);
  };
  const cancel = () => {
    setDeclined(true);
    router.replace("/");
  };

  return (
    <View testID="link-switch" style={{ flex: 1, backgroundColor: theme.colors.surface.default }}>
      <ConfirmSheet
        testID="link-switch-confirm"
        visible={!declined}
        title={t("switchTitle", { org: target.name })}
        message={t("switchMessage", {
          org: target.name,
          current: shell.activeOrg?.name ?? "",
          hasCurrent: shell.activeOrg ? "yes" : "no",
        })}
        rows={[
          { label: t("fromRow"), value: shell.activeOrg?.name ?? t("none") },
          { label: t("toRow"), value: target.name, strong: true },
        ]}
        confirmLabel={t("switchConfirm", { org: target.name })}
        onConfirm={confirm}
        onCancel={cancel}
      />
    </View>
  );
}
