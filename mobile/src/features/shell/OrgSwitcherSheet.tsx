// Y-01-T20 / T21: the organisation switcher — a sheet from the header avatar (and the full-screen
// chooser when several organisations exist and none is chosen yet).
import { useRouter } from "expo-router";
import { View } from "react-native";

import { useSession } from "@/auth";
import { useT } from "@/i18n";
import { Button, Icon, ListRow, Sheet, useTheme } from "@/ui";

import type { MyOrganisation } from "./organisations";
import { useShell } from "./ShellProvider";

export interface OrgListProps {
  organisations: readonly MyOrganisation[];
  activeOrgId: string | null;
  onSelect: (org: MyOrganisation) => void;
}

/** One row per organisation: name, the person's role there, a check on the current one. */
export function OrgList({ organisations, activeOrgId, onSelect }: OrgListProps) {
  const theme = useTheme();
  const t = useT("mobileShell.orgSwitcher");
  const tRole = useT("auth.invite");
  return (
    <View testID="org-list" style={{ gap: theme.space["0-5"] }}>
      {organisations.map((org) => {
        const current = org.id === activeOrgId;
        const role = roleLabel(org, t, tRole);
        return (
          <ListRow
            key={org.id}
            testID={`org-row-${org.id}`}
            title={org.name}
            subtitle={role}
            accessibilityLabel={[org.name, role, current ? t("current") : null]
              .filter(Boolean)
              .join(", ")}
            accessibilityHint={current ? undefined : t("switchHint")}
            value={current ? <Icon name="check" accessibilityLabel={t("current")} /> : undefined}
            showChevron={false}
            onPress={() => onSelect(org)}
          />
        );
      })}
    </View>
  );
}

type T = ReturnType<typeof useT>;

/**
 * "Owner", "Employee"… (the web's role names, `auth.invite.role`) or "Through <practice>" for an
 * accountant reaching the organisation through a practice.
 */
export function roleLabel(org: MyOrganisation, t: T, tRole: T): string {
  if (org.membership) return tRole("role", { role: org.membership.role });
  const practice = org.via_practices[0]?.practice_name;
  return practice ? t("viaPractice", { practice }) : "";
}

/** The sheet: choose → the organisation becomes active and the app opens its Home. */
export function OrgSwitcherSheet() {
  const theme = useTheme();
  const t = useT("mobileShell.orgSwitcher");
  const router = useRouter();
  const signOut = useSession((s) => s.signOut);
  const { organisations, activeOrg, switchOrg, orgSwitcherVisible, closeOrgSwitcher } = useShell();

  const select = (org: MyOrganisation) => {
    closeOrgSwitcher();
    if (org.id === activeOrg?.id) return;
    switchOrg(org);
    // Back to the root: the stack of the previous organisation's screens goes away.
    if (router.canDismiss()) router.dismissAll();
    router.replace("/");
  };

  return (
    <Sheet
      testID="org-switcher"
      visible={orgSwitcherVisible}
      onClose={closeOrgSwitcher}
      title={t("title")}
      footer={
        <Button
          testID="sign-out"
          label={t("signOut")}
          variant="secondary"
          onPress={() => {
            closeOrgSwitcher();
            void signOut("user");
          }}
        />
      }
    >
      <View style={{ paddingBottom: theme.space["2"] }}>
        <OrgList
          organisations={organisations}
          activeOrgId={activeOrg?.id ?? null}
          onSelect={select}
        />
      </View>
    </Sheet>
  );
}
