/**
 * GatedCard (Y-01-T08, gap-14): a feature outside the organisation's package is shown, never
 * hidden or silently redirected — the card names the product ("Included in Payroll"), says the
 * package doesn't include it yet and to ask the organisation's owner. Subscriptions are never sold
 * in the app and the card links nowhere — no web packages page, button or call to action, on
 * either platform (App Store 3.1.1 / 3.1.3, Play payments policy: docs/mobile/store-checklist.md
 * A8 / G7, finding 4 closed by Y-02-T45). All text comes from i18n (mobileUi.gated).
 */
import { View } from "react-native";

import { useT } from "@/i18n";
import { Text, useTheme } from "@/theme";

import { Icon } from "./icons/Icon";

export interface GatedCardProps {
  /** The product's display name in the current language (from the API / catalogue). */
  product: string;
  /** The feature being opened ("Loans"); optional. */
  feature?: string;
  /**
   * @deprecated Ignored: the card never links to the web packages page (store rules, A8 / G7).
   * Kept so existing callers compile.
   */
  webUrl?: string;
  /** @deprecated Ignored: everyone is told to ask the organisation's owner. */
  canManage?: boolean;
  /** @deprecated Ignored (no link). */
  onOpenWeb?: (url: string) => void;
  testID?: string;
}

export function GatedCard({ product, feature, testID }: GatedCardProps) {
  const theme = useTheme();
  const t = useT("mobileUi.gated");
  const title = t("title", { product });
  const body = feature ? t("body", { feature, product }) : t("bodyNoFeature", { product });
  return (
    <View
      testID={testID}
      style={{
        gap: theme.space["3"],
        padding: theme.space["4"],
        borderRadius: theme.radius.xl,
        borderWidth: 1,
        borderColor: theme.colors.border.default,
        backgroundColor: theme.colors.surface.accentSubtle,
      }}
    >
      <View
        accessible
        accessibilityRole="text"
        accessibilityLabel={`${title}. ${body} ${t("askOwner")}`}
        style={{ gap: theme.space["2"] }}
      >
        <View style={{ flexDirection: "row", alignItems: "center", gap: theme.space["2"] }}>
          <Icon name="lock" color={theme.colors.text.default} />
          <View style={{ flex: 1 }}>
            <Text variant="subheading">{title}</Text>
          </View>
        </View>
        <Text>{body}</Text>
        <Text tone="muted">{t("askOwner")}</Text>
      </View>
    </View>
  );
}
