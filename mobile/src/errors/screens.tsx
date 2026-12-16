/**
 * Y-01-T32: full-screen (or in-card) states for refused requests — never a redirect, never data.
 *
 *   GatedScreen      402: GatedCard naming the product the backend sent ("Included in Payroll");
 *                    read-only organisation (unpaid / trial ended): why, and the web link.
 *   PermissionScreen 403: the backend's reason in the user's language ("Your approval limit…").
 *   NotFoundScreen   404: "Not found in this organisation" — also for another organisation's
 *                    record (the backend does not say which, neither do we).
 *   RouteNotFoundScreen: an app link / route that doesn't exist (app/+not-found.tsx).
 */
import type { ReactNode } from "react";
import { Linking, ScrollView, View } from "react-native";

import { resolveApiBaseUrl, type GatedError, type PermissionError } from "@/api";
import { useT } from "@/i18n";
import { EmptyState, GatedCard, shortReference, Text, useTheme } from "@/ui";

/** The web page with the organisation's packages (subscriptions are never sold in the app). */
export function packagesWebUrl(org?: string | null, baseUrl: string = resolveApiBaseUrl()): string {
  return org ? `${baseUrl}/o/${encodeURIComponent(org)}/settings/subscription` : `${baseUrl}/`;
}

function Screen({ children, testID }: { children: ReactNode; testID?: string }) {
  const theme = useTheme();
  return (
    <ScrollView
      testID={testID}
      contentContainerStyle={{ flexGrow: 1, justifyContent: "center", padding: theme.space["4"] }}
    >
      {children}
    </ScrollView>
  );
}

function Reference({ reference }: { reference: string | null | undefined }) {
  const t = useT("mobileUi.error");
  if (!reference) return null;
  const code = shortReference(reference);
  return (
    <Text
      variant="caption"
      tone="subtle"
      align="center"
      selectable
      accessibilityLabel={t("referenceSpoken", { code })}
    >
      {t("reference", { code })}
    </Text>
  );
}

export interface GatedScreenProps {
  error: GatedError;
  /** The organisation (for the web link); default the web app's home. */
  org?: string | null;
  /** Override the packages page URL. */
  packagesUrl?: string;
  /** Owner/admin: may change the subscription (otherwise "ask your owner"). */
  canManage?: boolean;
  onOpenWeb?: (url: string) => void;
  /** Inside a card instead of a whole screen. */
  compact?: boolean;
}

export function GatedScreen({
  error,
  org,
  packagesUrl,
  canManage = false,
  onOpenWeb,
  compact = false,
}: GatedScreenProps) {
  const t = useT("mobilePlatform.errors");
  const url = packagesUrl ?? packagesWebUrl(org);
  const open = (target: string) => (onOpenWeb ? onOpenWeb(target) : void Linking.openURL(target));
  const body =
    error.kind === "read_only" ? (
      <EmptyState
        testID="gated-read-only"
        icon="lock"
        title={t("readOnly.title")}
        body={`${error.message && !/^HTTP \d+$/.test(error.message) ? `${error.message} ` : ""}${t(
          canManage ? "readOnly.bodyOwner" : "readOnly.bodyMember",
        )}`}
        action={{ label: t("readOnly.action"), onPress: () => open(url) }}
      />
    ) : (
      <GatedCard
        testID="gated-card"
        product={error.productName ?? error.product ?? t("gated.unknownProduct")}
        webUrl={url}
        canManage={canManage}
        onOpenWeb={onOpenWeb}
      />
    );
  return compact ? body : <Screen testID="gated-screen">{body}</Screen>;
}

export interface PermissionScreenProps {
  error: PermissionError;
  onBack?: () => void;
  compact?: boolean;
}

export function PermissionScreen({ error, onBack, compact = false }: PermissionScreenProps) {
  const t = useT("mobilePlatform.errors.permission");
  const theme = useTheme();
  const reason = error.message && !/^HTTP \d+$/.test(error.message) ? error.message : null;
  const content = (
    <View testID="permission-state" style={{ gap: theme.space["2"] }}>
      <EmptyState
        icon="lock"
        title={t("title")}
        body={reason ? `${reason} ${t("ask")}` : t("body")}
        action={onBack ? { label: t("back"), onPress: onBack } : undefined}
      />
      <Reference reference={error.reference} />
    </View>
  );
  return compact ? content : <Screen testID="permission-screen">{content}</Screen>;
}

export interface NotFoundScreenProps {
  reference?: string | null;
  onBack?: () => void;
  compact?: boolean;
}

export function NotFoundScreen({ reference, onBack, compact = false }: NotFoundScreenProps) {
  const t = useT("mobilePlatform.errors.notFound");
  const theme = useTheme();
  const content = (
    <View testID="not-found-state" style={{ gap: theme.space["2"] }}>
      <EmptyState
        icon="search"
        title={t("title")}
        body={t("body")}
        action={onBack ? { label: t("back"), onPress: onBack } : undefined}
      />
      <Reference reference={reference} />
    </View>
  );
  return compact ? content : <Screen testID="not-found-screen">{content}</Screen>;
}

export function RouteNotFoundScreen({ onHome }: { onHome: () => void }) {
  const t = useT("mobilePlatform.errors.route");
  return (
    <Screen testID="route-not-found">
      <EmptyState
        icon="search"
        title={t("title")}
        body={t("body")}
        action={{ label: t("home"), onPress: onHome }}
      />
    </Screen>
  );
}
