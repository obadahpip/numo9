// Y-01-T20: the stand-in of a screen a feature agent builds next (Y-02 / Y-03). Each tab and
// detail route imports its screen from src/features/<area>/; replacing that export is all a
// feature needs to do (README "Shell and navigation").
import { useLocalSearchParams } from "expo-router";
import { View } from "react-native";

import { useT } from "@/i18n";
import { EmptyState, useTheme, type IconName } from "@/ui";

export type PlaceholderKey =
  | "home"
  | "sales"
  | "capture"
  | "approvals"
  | "more"
  | "pay"
  | "requests"
  | "time"
  | "search"
  | "notifications"
  | "bill"
  | "expenseClaim"
  | "taxPayment"
  | "invoice"
  | "captureReview"
  | "payStub"
  | "slip"
  | "leaveRequest";

export interface PlaceholderScreenProps {
  screen: PlaceholderKey;
  icon?: IconName;
}

export function PlaceholderScreen({ screen, icon = "document" }: PlaceholderScreenProps) {
  const theme = useTheme();
  const t = useT("mobileShell.placeholder");
  const { id } = useLocalSearchParams<{ id?: string }>();
  return (
    <View
      testID={`placeholder-${screen}`}
      style={{
        flex: 1,
        justifyContent: "center",
        padding: theme.space["4"],
        backgroundColor: theme.colors.surface.default,
      }}
    >
      <EmptyState
        icon={icon}
        title={t(`titles.${screen}`)}
        body={id ? t("bodyWithReference", { id: String(id).slice(0, 8) }) : t("body")}
      />
    </View>
  );
}
