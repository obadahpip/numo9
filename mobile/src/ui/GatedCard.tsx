/**
 * GatedCard (Y-01-T08, gap-14): a feature outside the organisation's package is shown, never
 * hidden or silently redirected — the card names the product ("Included in Payroll"), says the
 * package doesn't include it yet, and links to the packages page on the web (subscriptions are
 * never sold in the app). People who can't manage the subscription are told to ask the owner.
 * All text comes from i18n (mobileUi.gated).
 */
import { Linking, View } from "react-native";

import { useT } from "@/i18n";
import { Text, useTheme } from "@/theme";

import { Button } from "./Button";
import { Icon } from "./icons/Icon";

export interface GatedCardProps {
  /** The product's display name in the current language (from the API / catalogue). */
  product: string;
  /** The feature being opened ("Loans"); optional. */
  feature?: string;
  /** The web page with the packages (opens in the browser). */
  webUrl: string;
  /** The person can change the subscription (owner/admin); otherwise "ask your owner". */
  canManage?: boolean;
  /** Override how the link opens (tests, in-app browser). Default Linking.openURL. */
  onOpenWeb?: (url: string) => void;
  testID?: string;
}

export function GatedCard({
  product,
  feature,
  webUrl,
  canManage = false,
  onOpenWeb,
  testID,
}: GatedCardProps) {
  const theme = useTheme();
  const t = useT("mobileUi.gated");
  const title = t("title", { product });
  const body = feature ? t("body", { feature, product }) : t("bodyNoFeature", { product });
  const open = () => (onOpenWeb ? onOpenWeb(webUrl) : void Linking.openURL(webUrl));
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
        accessibilityLabel={`${title}. ${body}${canManage ? "" : ` ${t("askOwner")}`}`}
        style={{ gap: theme.space["2"] }}
      >
        <View style={{ flexDirection: "row", alignItems: "center", gap: theme.space["2"] }}>
          <Icon name="lock" color={theme.colors.text.default} />
          <View style={{ flex: 1 }}>
            <Text variant="subheading">{title}</Text>
          </View>
        </View>
        <Text>{body}</Text>
        {canManage ? null : <Text tone="muted">{t("askOwner")}</Text>}
      </View>
      <Button
        label={t("seePackages")}
        icon="external"
        variant={canManage ? "primary" : "secondary"}
        accessibilityHint={t("opensBrowser")}
        onPress={open}
      />
    </View>
  );
}
