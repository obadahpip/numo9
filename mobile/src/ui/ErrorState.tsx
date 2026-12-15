/**
 * ErrorState (Y-01-T08): names the problem and the fix, offers Retry, and always shows a short
 * reference code for support ("Ref: 7F3A") — §3.5: never "Something went wrong" alone.
 * Use one per card so one failing card doesn't blank the screen (gap-05).
 */
import { View } from "react-native";

import { useT } from "@/i18n";
import { Text, useTheme } from "@/theme";

import { Button } from "./Button";
import { Icon } from "./icons/Icon";

/**
 * A 4-character support code: derived from the request id when there is one (the support team
 * finds the request in Sentry/logs by its suffix), otherwise random.
 */
export function shortReference(requestId?: string | null): string {
  const source = requestId ?? `${Date.now()}-${Math.random()}`;
  let hash = 0x811c9dc5;
  for (let i = 0; i < source.length; i += 1) {
    hash ^= source.charCodeAt(i);
    hash = Math.imul(hash, 0x01000193) >>> 0;
  }
  return hash.toString(16).toUpperCase().padStart(8, "0").slice(-4);
}

export interface ErrorStateProps {
  /** Default: "This didn't load". */
  title?: string;
  /** The cause and the fix. Default: check the connection, then try again. */
  body?: string;
  /** Short support code; see `shortReference(requestId)`. */
  reference: string;
  onRetry?: () => void;
  retrying?: boolean;
  /** Smaller layout for a card on a dashboard. */
  compact?: boolean;
  testID?: string;
}

export function ErrorState({
  title,
  body,
  reference,
  onRetry,
  retrying = false,
  compact = false,
  testID,
}: ErrorStateProps) {
  const theme = useTheme();
  const t = useT("mobileUi.error");
  return (
    <View
      testID={testID}
      style={{
        alignItems: compact ? "flex-start" : "center",
        gap: theme.space[compact ? "2" : "3"],
        padding: theme.space[compact ? "3" : "6"],
      }}
    >
      <View
        accessible
        accessibilityRole="alert"
        accessibilityLabel={[
          title ?? t("defaultTitle"),
          body ?? t("defaultBody"),
          t("referenceSpoken", { code: reference }),
        ].join(". ")}
        style={{ alignItems: compact ? "flex-start" : "center", gap: theme.space["2"] }}
      >
        <Icon name="warning" size={compact ? 20 : 32} color={theme.colors.text.danger} />
        <Text variant={compact ? "bodyStrong" : "heading"} align={compact ? "left" : "center"}>
          {title ?? t("defaultTitle")}
        </Text>
        <Text tone="muted" align={compact ? "left" : "center"}>
          {body ?? t("defaultBody")}
        </Text>
        <Text
          variant="caption"
          tone="subtle"
          selectable
          testID={testID ? `${testID}-ref` : undefined}
        >
          {t("reference", { code: reference })}
        </Text>
      </View>
      {onRetry ? (
        <Button
          label={t("retry")}
          icon="refresh"
          variant="secondary"
          loading={retrying}
          onPress={onRetry}
          fullWidth={!compact}
        />
      ) : null}
    </View>
  );
}
