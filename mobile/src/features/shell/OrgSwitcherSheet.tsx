// Y-01-T20 / T21: the organisation switcher — a sheet from the header avatar (and the full-screen
// chooser when several organisations exist and none is chosen yet).
//
// - One row per organisation: name, the person's role there (the web's role names), and labels:
//   Demo, Trial, Founding, Read-only… (never by colour alone: chips carry text + icon).
// - More than 7 organisations → a search field (accent- and typo-tolerant, searchItems from @/ui).
// - Choosing one makes it active (persisted: the app reopens in it) and opens its Home; every
//   query key carries the organisation id, so nothing of the previous organisation is shown.
import { useRouter } from "expo-router";
import { useMemo, useState } from "react";
import { View } from "react-native";

import { useSession } from "@/auth";
import { useT } from "@/i18n";
import {
  Button,
  Icon,
  ListRow,
  SEARCH_THRESHOLD,
  SearchField,
  Sheet,
  StatusChip,
  Text,
  searchItems,
  useTheme,
  type StatusTone,
} from "@/ui";

import type { MyOrganisation } from "./organisations";
import { useShell } from "./ShellProvider";

type T = ReturnType<typeof useT>;

export type OrgLabel = "demo" | "trial" | "founding" | "readOnly" | "grace" | "cancelled";

const LABEL_TONES: Record<OrgLabel, StatusTone> = {
  demo: "info",
  trial: "neutral",
  founding: "accent",
  readOnly: "warning",
  grace: "warning",
  cancelled: "danger",
};

/** The labels of an organisation in the switcher (status from the server, founding badge). */
export function orgLabels(org: Pick<MyOrganisation, "status" | "founding">): OrgLabel[] {
  const labels: OrgLabel[] = [];
  if (org.status === "demo") labels.push("demo");
  if (org.status === "trial") labels.push("trial");
  if (org.status === "read_only") labels.push("readOnly");
  if (org.status === "grace") labels.push("grace");
  if (org.status === "cancelled") labels.push("cancelled");
  if (org.founding) labels.push("founding");
  return labels;
}

/**
 * "Owner", "Employee"… (the web's role names, `auth.invite.role`) or "Through <practice>" for an
 * accountant reaching the organisation through a practice.
 */
export function roleLabel(org: MyOrganisation, t: T, tRole: T): string {
  if (org.membership) return tRole("role", { role: org.membership.role });
  const practice = org.via_practices[0]?.practice_name;
  return practice ? t("viaPractice", { practice }) : "";
}

export interface OrgListProps {
  organisations: readonly MyOrganisation[];
  activeOrgId: string | null;
  onSelect: (org: MyOrganisation) => void;
}

/** The list, with a search field when there are more than 7 organisations. */
export function OrgList({ organisations, activeOrgId, onSelect }: OrgListProps) {
  const theme = useTheme();
  const t = useT("mobileShell.orgSwitcher");
  const tRole = useT("auth.invite");
  const [query, setQuery] = useState("");
  const searchable = organisations.length > SEARCH_THRESHOLD;
  const rows = useMemo(() => {
    if (!searchable) return organisations;
    const items = organisations.map((org) => ({
      org,
      label: org.name,
      keywords: org.via_practices.map((v) => v.practice_name),
    }));
    return searchItems(items, query).map((item) => item.org);
  }, [organisations, query, searchable]);

  return (
    <View testID="org-list" style={{ gap: theme.space["2"] }}>
      {searchable ? (
        <SearchField
          testID="org-search"
          value={query}
          onChangeText={setQuery}
          label={t("search")}
        />
      ) : null}
      {searchable && rows.length === 0 ? (
        <Text tone="muted" testID="org-search-empty" accessibilityLiveRegion="polite">
          {t("noResults")}
        </Text>
      ) : null}
      <View style={{ gap: theme.space["0-5"] }}>
        {rows.map((org) => {
          const current = org.id === activeOrgId;
          const role = roleLabel(org, t, tRole);
          const labels = orgLabels(org).map((label) => ({ label, text: t(`labels.${label}`) }));
          return (
            <ListRow
              key={org.id}
              testID={`org-row-${org.id}`}
              title={org.name}
              subtitle={role || undefined}
              accessibilityLabel={[
                org.name,
                role,
                ...labels.map((l) => l.text),
                current ? t("current") : null,
              ]
                .filter(Boolean)
                .join(", ")}
              accessibilityHint={current ? undefined : t("switchHint")}
              value={current ? <Icon name="check" /> : undefined}
              detail={
                labels.length > 0 ? (
                  <View style={{ flexDirection: "row", flexWrap: "wrap", gap: theme.space["1"] }}>
                    {labels.map((l) => (
                      <StatusChip
                        key={l.label}
                        testID={`org-label-${org.id}-${l.label}`}
                        label={l.text}
                        tone={LABEL_TONES[l.label]}
                      />
                    ))}
                  </View>
                ) : undefined
              }
              showChevron={false}
              onPress={() => onSelect(org)}
            />
          );
        })}
      </View>
    </View>
  );
}

/** The sheet: choose → the organisation becomes active and the app opens its Home. */
export function OrgSwitcherSheet() {
  const theme = useTheme();
  const t = useT("mobileShell.orgSwitcher");
  const tSettings = useT("mobileSettings.menu");
  const router = useRouter();
  const signOut = useSession((s) => s.signOut);
  const { organisations, activeOrg, switchOrg, orgSwitcherVisible, closeOrgSwitcher, experience } =
    useShell();
  const tProfile = useT("mobileEmployee.profile");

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
        <View style={{ gap: theme.space["2"] }}>
          {/* Y-03-T22: the employee's profile, from the header avatar. */}
          {experience === "employee" ? (
            <Button
              testID="open-profile"
              label={tProfile("open")}
              variant="secondary"
              onPress={() => {
                closeOrgSwitcher();
                router.push("/profile");
              }}
            />
          ) : null}

          {/* Y-02-T44: Settings for both experiences (employees have no More tab). */}
          <Button
            testID="open-settings"
            label={tSettings("settings")}
            variant="ghost"
            onPress={() => {
              closeOrgSwitcher();
              router.push("/settings");
            }}
          />
          <Button
            testID="sign-out"
            label={t("signOut")}
            variant="secondary"
            onPress={() => {
              closeOrgSwitcher();
              void signOut("user");
            }}
          />
        </View>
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
