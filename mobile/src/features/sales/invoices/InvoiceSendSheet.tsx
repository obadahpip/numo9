// Y-02-T17: approve & send — the detail's Send opens a ConfirmSheet with the total, the
// customer's email and the language of the email and PDF (en-CA / fr-CA, from the web's email
// defaults). Ledger-affecting, so online-only ("Needs connection"). A draft is approved first
// (POST …/approve: the server posts the balanced journal — Dr accounts receivable, Cr revenue,
// Cr GST/HST — and numbers the invoice), then emailed (POST …/email) with the subject and
// message re-drafted for the number it now has; the result says what happened ("Invoice 101
// approved and sent to ap@… · Awaiting payment"). An approval rule that needs an approver stops
// at Awaiting approval and says so.
import { useQueryClient } from "@tanstack/react-query";
import { Stack, useLocalSearchParams, useRouter } from "expo-router";
import { useCallback, useState, type ReactNode } from "react";
import { View } from "react-native";

import { ApiError } from "@/api";
import { useWriteGuard } from "@/entitlements";
import { QueryErrorView } from "@/errors";
import { useShell } from "@/features/shell/ShellProvider";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { useApi } from "@/shell/api";
import { ConfirmSheet, SegmentedFilter, SkeletonList, Text, useSnackbar, useTheme } from "@/ui";

import { invoiceKeys, useInvoice, type InvoiceDetail } from "./api";
import { approveInvoice, emailInvoice, fetchEmailDefaults, useEmailDefaults } from "./editorApi";
import { invoiceRoutes } from "./navigation";

/** Statuses Send applies to: a draft (approve and send) or a posted invoice not paid / void. */
const SENDABLE = new Set(["draft", "approved", "sent", "partially_paid"]);

export interface InvoiceSendAction {
  /** Show the Send button (status; permissions are checked by the action bar). */
  visible: boolean;
  /** Open the approve-and-send confirm sheet. */
  start: () => void;
  /** The sheet — render it once next to the button. */
  sheet: ReactNode;
}

/** The action bar's Send: the approve-and-send ConfirmSheet (online-only). */
export function useInvoiceSendAction(
  invoice: InvoiceDetail | undefined,
  orgId: string | null = null,
  onDone?: () => void,
): InvoiceSendAction {
  const [open, setOpen] = useState(false);
  const start = useCallback(() => setOpen(true), []);
  const sheet =
    invoice && orgId ? (
      <InvoiceSendSheet
        visible={open}
        orgId={orgId}
        invoice={invoice}
        onClose={() => {
          setOpen(false);
          onDone?.();
        }}
      />
    ) : null;
  return { visible: !!invoice && SENDABLE.has(invoice.status), start, sheet };
}

export function InvoiceSendSheet({
  visible,
  orgId,
  invoice,
  onClose,
}: {
  visible: boolean;
  orgId: string;
  invoice: InvoiceDetail;
  onClose: () => void;
}) {
  const theme = useTheme();
  const t = useT("mobileInvoices.send");
  const api = useApi();
  const client = useQueryClient();
  const snackbar = useSnackbar();
  const f = useFormat();
  const [language, setLanguage] = useState<string | null>(null);
  const defaults = useEmailDefaults(orgId, invoice.id, language, visible);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const draft = invoice.status === "draft";
  // Y-02-T45: a draft is approved (posted) first, then sent.
  const online = useWriteGuard(
    draft ? "accounting.sales_invoices.approve" : "accounting.sales_invoices.write",
  );
  const number = invoice.number_display || invoice.number;
  const email = defaults.data;
  const chosen = language ?? email?.language ?? null;
  const recipients = email?.to ?? [];

  const close = () => {
    setError(null);
    setLanguage(null);
    onClose();
  };

  const confirm = online.guard(() => {
    if (!email || !recipients.length) return;
    setSending(true);
    setError(null);
    const run = async () => {
      let shown = number;
      if (draft) {
        const approved = await approveInvoice(api, orgId, invoice.id);
        shown = approved.number_display || approved.number || number;
        if (approved.status === "awaiting_approval") {
          return t("awaitingApproval");
        }
      }
      try {
        // The subject and message carry the number the invoice has now (a draft had none).
        const fresh = draft ? await fetchEmailDefaults(api, orgId, invoice.id, chosen) : email;
        await emailInvoice(api, orgId, invoice.id, {
          to: recipients,
          subject: fresh.subject,
          message: fresh.message,
          language: chosen ?? fresh.language,
        });
      } catch (sendError) {
        if (!draft) throw sendError;
        const reason = sendError instanceof ApiError ? sendError.message : t("emailFailed");
        return t("approvedNotSent", { number: shown, reason });
      }
      return t(draft ? "approvedAndSent" : "sent", { number: shown, to: recipients.join(", ") });
    };
    void run()
      .then((message) => {
        void client.invalidateQueries({ queryKey: invoiceKeys.all(orgId) });
        snackbar.show({ message });
        close();
      })
      .catch((failure: unknown) => {
        setError(failure instanceof ApiError ? failure.message : t("failed"));
        void client.invalidateQueries({ queryKey: invoiceKeys.detail(orgId, invoice.id) });
      })
      .finally(() => setSending(false));
  });

  const rows = [
    { label: t("customer"), value: invoice.customer.name },
    { label: t("total"), amount: invoice.total, currency: invoice.currency, strong: true },
    {
      label: t("to"),
      value: defaults.isPending ? t("loading") : recipients.join(", ") || t("noEmail"),
    },
  ];
  const languages = email?.languages ?? ["en-ca", "fr-ca"];
  const reason =
    online.disabledReason ??
    (defaults.isPending ? t("loading") : !recipients.length ? t("noRecipient") : undefined);

  return (
    <ConfirmSheet
      testID="invoice-send"
      visible={visible}
      title={draft ? t("titleDraft") : t("title", { number })}
      rows={rows}
      message={draft ? t("approveMessage") : t("sendMessage")}
      confirmLabel={
        draft
          ? t("confirmDraft", { total: f.money(invoice.total, { currency: invoice.currency }) })
          : t("confirm")
      }
      loading={sending}
      confirmDisabledReason={reason}
      onCancel={close}
      onConfirm={confirm}
    >
      <View style={{ gap: theme.space["2"] }}>
        <Text variant="label">{t("language")}</Text>
        <SegmentedFilter
          testID="invoice-send-language"
          accessibilityLabel={t("language")}
          options={languages.map((code) => ({
            value: code,
            label: t("languageName", { code: code.slice(0, 2) }),
          }))}
          value={chosen ?? languages[0] ?? "en-ca"}
          onChange={setLanguage}
        />
        {defaults.isError ? (
          <Text tone="danger" testID="invoice-send-defaults-error">
            {defaults.error instanceof ApiError ? defaults.error.message : t("failed")}
          </Text>
        ) : null}
        {error ? (
          <Text tone="danger" testID="invoice-send-error" accessibilityRole="alert">
            {error}
          </Text>
        ) : null}
      </View>
    </ConfirmSheet>
  );
}

/** Route /invoices/[id]/send (a link or a push): the invoice's send sheet; closing goes back. */
export function InvoiceSendScreen() {
  const theme = useTheme();
  const t = useT("mobileInvoices.send");
  const router = useRouter();
  const params = useLocalSearchParams<{ id?: string }>();
  const id = typeof params.id === "string" ? params.id : null;
  const { activeOrg } = useShell();
  const orgId = activeOrg?.id ?? null;
  const invoice = useInvoice(orgId, id, { alwaysRefetch: true });
  const close = () => (router.canGoBack() ? router.back() : router.replace(invoiceRoutes.list()));
  return (
    <View
      testID="invoice-send-screen"
      style={{ flex: 1, padding: theme.space["4"], backgroundColor: theme.colors.surface.subtle }}
    >
      <Stack.Screen options={{ title: t("screenTitle") }} />
      {invoice.data && orgId ? (
        <InvoiceSendSheet visible orgId={orgId} invoice={invoice.data} onClose={close} />
      ) : invoice.isError ? (
        <QueryErrorView
          error={invoice.error}
          org={orgId}
          onRetry={() => void invoice.refetch()}
          retrying={invoice.isFetching}
        />
      ) : (
        <SkeletonList rows={4} />
      )}
    </View>
  );
}
