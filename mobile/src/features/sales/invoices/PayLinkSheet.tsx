// Y-02-T20: the pay link share sheet — the invoice's chain pay link (D-08 / P-02: ONE link for
// 101, 101-1, 101-2…; the pay page always charges the current revision, so a link shared before a
// revision opens the revised invoice), as a QR code, Copy (expo-clipboard) and Share (the share
// sheet). States from GET …/online-payments `chain.status`: active; Stripe not connected
// (`available: false`) → set up on the web; paid / draft / turned off → why there is none;
// revoked → "Create pay link" (sales.invoices.send, online only).
import { Linking, View } from "react-native";
import QRCode from "react-native-qrcode-svg";

import { resolveApiBaseUrl } from "@/api";
import { QueryErrorView } from "@/errors";
import { useT } from "@/i18n";
import { useOnlineAction } from "@/net";
import { Button, EmptyState, Sheet, SkeletonList, Text, useSnackbar, useTheme } from "@/ui";

import { useCreateChainLink, useOnlinePayments, type InvoiceDetail } from "./api";
import { copyText, shareLink } from "./device";

/** The web page where the organisation connects Stripe (payments are set up on the web only). */
export function paymentsWebUrl(org: string | null, baseUrl: string = resolveApiBaseUrl()): string {
  return org ? `${baseUrl}/o/${encodeURIComponent(org)}/settings/payments` : `${baseUrl}/`;
}

export interface PayLinkSheetProps {
  visible: boolean;
  onClose: () => void;
  orgId: string | null;
  invoice: InvoiceDetail;
  canCreate: boolean;
}

export function PayLinkSheet({ visible, onClose, orgId, invoice, canCreate }: PayLinkSheetProps) {
  const theme = useTheme();
  const t = useT("mobileInvoices.payLink");
  const snackbar = useSnackbar();
  const online = useOnlineAction();
  const query = useOnlinePayments(orgId, invoice.id, visible);
  const create = useCreateChainLink(orgId, invoice.id);
  const number = invoice.number_display || invoice.number;
  const body = query.data;

  let content;
  if (query.isPending) {
    content = <SkeletonList rows={3} />;
  } else if (!body) {
    content = (
      <QueryErrorView
        compact
        error={query.error}
        org={orgId}
        onRetry={() => void query.refetch()}
      />
    );
  } else if (!body.available || body.chain.status === "unavailable") {
    content = (
      <EmptyState
        testID="paylink-not-connected"
        icon="wallet"
        title={t("notConnectedTitle")}
        body={t("notConnectedBody")}
        action={{
          label: t("openWeb"),
          onPress: () => void Linking.openURL(paymentsWebUrl(orgId)),
        }}
      />
    );
  } else if (body.chain.status === "active" && body.chain.url) {
    const url = body.chain.url;
    content = (
      <View testID="paylink-active" style={{ gap: theme.space["3"], alignItems: "center" }}>
        <Text>{t("intro", { number })}</Text>
        <View
          testID="paylink-qr"
          accessible
          accessibilityRole="image"
          accessibilityLabel={t("qr", { number })}
          style={{
            padding: theme.space["3"],
            backgroundColor: "#FFFFFF",
            borderRadius: theme.radius.md,
          }}
        >
          <QRCode value={url} size={180} ecl="M" />
        </View>
        <Text testID="paylink-url" selectable variant="caption">
          {url}
        </Text>
        <Text tone="muted" variant="caption">
          {t("views", { count: body.chain.views })}
        </Text>
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: theme.space["2"] }}>
          <Button
            testID="paylink-copy"
            label={t("copy")}
            icon="check"
            onPress={() => void copyText(url).then(() => snackbar.show({ message: t("copied") }))}
          />
          <Button
            testID="paylink-share"
            variant="secondary"
            label={t("share")}
            icon="external"
            onPress={() => void shareLink(url, t("shareMessage", { number, url }))}
          />
        </View>
      </View>
    );
  } else if (body.chain.status === "revoked") {
    content = (
      <EmptyState
        testID="paylink-revoked"
        icon="lock"
        title={t("revoked")}
        {...(canCreate
          ? {
              action: {
                label: t("create"),
                onPress: online.guard(() => create.mutate()),
                ...(online.disabledReason ? { disabledReason: online.disabledReason } : {}),
              },
            }
          : {})}
      />
    );
  } else {
    const key =
      body.chain.status === "paid"
        ? "paid"
        : body.chain.status === "not_included"
          ? "notIncluded"
          : "none";
    content = <EmptyState testID={`paylink-${body.chain.status}`} icon="info" title={t(key)} />;
  }

  return (
    <Sheet testID="paylink-sheet" visible={visible} onClose={onClose} title={t("title")} scrollable>
      {content}
    </Sheet>
  );
}
