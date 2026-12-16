// Y-02-T45: the organisation's state on every owner screen — under the header, outside the work
// area (like the web's read-only banner, U-03-T12): read-only (the reason and since when; you can
// still view everything; ask the organisation's owner), grace (days left before read-only after a
// failed payment), demo (sample data) + the "Demo" watermark over the content. An account-state
// notice, never a promotion: nothing in the normal state, and no link to buy or manage the
// subscription (store-checklist A8 / G7).
import { View } from "react-native";

import { useEntitlements, useOrgState, type OrgState } from "@/entitlements";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { useActiveOrgId } from "@/state";
import { Icon, Text, useTheme } from "@/ui";

import { useOptionalShell } from "./ShellProvider";

/**
 * The organisation the screens show: the shell's active one once its organisations are loaded
 * (so the banner and the screen read the bootstrap together), else the stored one.
 */
function useBannerOrg(): string | null {
  const shell = useOptionalShell();
  const stored = useActiveOrgId();
  return shell ? (shell.activeOrg?.id ?? null) : stored;
}

/** The banner of the active organisation (tab header and every More screen). */
export function OrgStateBanner() {
  const theme = useTheme();
  const t = useT("mobileSettings.orgState");
  const org = useBannerOrg();
  const timeZone = useEntitlements(org, { passive: true }).data?.time_zone;
  const f = useFormat(timeZone || undefined);
  const state = useOrgState(org);
  const text = bannerText(state, t, (iso) => f.date(iso));
  if (!text) return null;
  const tone =
    state.kind === "read_only"
      ? { bg: theme.colors.surface.warningSubtle, icon: "lock" as const }
      : state.kind === "grace"
        ? { bg: theme.colors.surface.warningSubtle, icon: "warning" as const }
        : { bg: theme.colors.surface.infoSubtle, icon: "info" as const };
  return (
    <View
      testID={`org-state-banner-${state.kind}`}
      accessible
      accessibilityRole="alert"
      accessibilityLabel={`${text.title} ${text.body}`}
      style={{
        flexDirection: "row",
        gap: theme.space["2"],
        paddingHorizontal: theme.space["4"],
        paddingVertical: theme.space["2"],
        backgroundColor: tone.bg,
      }}
    >
      <Icon name={tone.icon} size={18} />
      <View style={{ flex: 1 }}>
        <Text variant="bodyStrong">{text.title}</Text>
        <Text variant="caption">{text.body}</Text>
      </View>
    </View>
  );
}

type Translate = ReturnType<typeof useT>;

export function bannerText(
  state: OrgState,
  t: Translate,
  date: (iso: string) => string,
): { title: string; body: string } | null {
  switch (state.kind) {
    case "read_only":
      return {
        title: state.since
          ? t("readOnly.titleSince", { date: date(state.since) })
          : t("readOnly.title"),
        body: `${t(`readOnly.reason.${state.readOnlyReason ?? "other"}`)} ${t("readOnly.body")}`,
      };
    case "grace":
      return {
        title: t("grace.title", { count: state.graceDaysLeft ?? 0 }),
        body: t("grace.body", { date: state.graceUntil ? date(state.graceUntil) : "" }),
      };
    case "demo":
      return { title: t("demo.title"), body: t("demo.body") };
    default:
      return null;
  }
}

/** "Demo" written across the content of a demo organisation (decorative; the banner says it). */
export function DemoWatermark() {
  const theme = useTheme();
  const t = useT("mobileSettings.orgState");
  const state = useOrgState(useBannerOrg());
  if (state.kind !== "demo") return null;
  return (
    <View
      testID="demo-watermark"
      pointerEvents="none"
      accessible={false}
      accessibilityElementsHidden
      importantForAccessibility="no-hide-descendants"
      style={{
        position: "absolute",
        top: 0,
        left: 0,
        right: 0,
        bottom: 0,
        alignItems: "center",
        justifyContent: "center",
      }}
    >
      <Text
        maxFontSizeMultiplier={1}
        style={{
          fontSize: 72,
          fontWeight: "800",
          letterSpacing: 8,
          opacity: 0.07,
          color: theme.colors.text.default,
          transform: [{ rotate: "-30deg" }],
        }}
      >
        {t("demo.watermark")}
      </Text>
    </View>
  );
}
