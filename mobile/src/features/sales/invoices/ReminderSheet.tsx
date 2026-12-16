// Y-02-T21: "Send reminder" (D-07) — the preview of the reminder the server would send now
// (POST …/reminders/send with dry_run: the template of the invoice's day — due soon / due today /
// overdue —, the customer's language, recipients, subject and text) and Send (online only,
// logged on the invoice's reminder log). The server applies the reminder rules; the reasons
// shown are the web's (`sales.reminders.rs.*`). The action itself is hidden for paid, void and
// disputed invoices (see reminderActionVisible).
import { View } from "react-native";

import { ApiError } from "@/api";
import { QueryErrorView } from "@/errors";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { useOnlineAction } from "@/net";
import { Button, Sheet, SkeletonList, Text, useSnackbar, useTheme } from "@/ui";

import {
  useReminderPreview,
  useSendReminder,
  type InvoiceDetail,
  type InvoiceReminders,
} from "./api";

const NEVER_REMINDED = new Set(["paid", "void", "draft", "awaiting_approval"]);
const HIDDEN_REASONS = new Set(["paid", "disputed", "void", "not_posted"]);

/** Send reminder is offered for a posted invoice still owed that the customer doesn't dispute. */
export function reminderActionVisible(
  invoice: InvoiceDetail,
  reminders: InvoiceReminders | undefined,
): boolean {
  if (NEVER_REMINDED.has(invoice.status) || invoice.disputed) return false;
  if (reminders && (reminders.disputed || HIDDEN_REASONS.has(reminders.reason))) return false;
  return true;
}

/** The web's reason labels (`sales.reminders.rs.*`) by the server's code. */
const REASONS: Record<string, string> = {
  below_minimum: "belowMinimum",
  credit_covered: "creditCovered",
  disputed: "disputed",
  no_due_date: "noDueDate",
  no_email: "noEmail",
  not_posted: "notPosted",
  opted_out: "optedOut",
  paid: "paid",
  paused: "paused",
  void: "void",
};

export interface ReminderSheetProps {
  visible: boolean;
  onClose: () => void;
  orgId: string | null;
  invoice: InvoiceDetail;
}

export function ReminderSheet({ visible, onClose, orgId, invoice }: ReminderSheetProps) {
  const theme = useTheme();
  const t = useT("mobileInvoices.reminder");
  const tReasons = useT("sales.reminders.rs");
  const f = useFormat();
  const snackbar = useSnackbar();
  const online = useOnlineAction();
  const preview = useReminderPreview(orgId, invoice.id, visible);
  const send = useSendReminder(orgId, invoice.id);
  const shown = preview.data;
  const reason = (code: string) => {
    const key = REASONS[code];
    return key ? tReasons(key) : tReasons("other", { code });
  };

  const submit = online.guard(() =>
    send.mutate(undefined, {
      onSuccess: (body) => {
        snackbar.show({ message: t("sent", { to: body.log.recipients.join(", ") }) });
        onClose();
      },
    }),
  );
  const refused = send.error instanceof ApiError ? send.error.message : null;

  return (
    <Sheet
      testID="reminder-sheet"
      visible={visible}
      onClose={onClose}
      title={t("title")}
      scrollable
      footer={
        shown ? (
          <Button
            testID="reminder-send"
            label={t("send")}
            fullWidth
            loading={send.isPending}
            disabled={!shown.eligible}
            {...(online.disabledReason ? { disabledReason: online.disabledReason } : {})}
            onPress={submit}
          />
        ) : undefined
      }
    >
      {preview.isPending ? (
        <SkeletonList rows={4} />
      ) : !shown ? (
        <QueryErrorView
          compact
          error={preview.error}
          org={orgId}
          onRetry={() => void preview.refetch()}
        />
      ) : (
        <View testID="reminder-preview" style={{ gap: theme.space["3"] }}>
          {!shown.eligible ? (
            <Text testID="reminder-cannot" tone="danger" accessibilityRole="alert">
              {t("cannot", { reason: reason(shown.reason) })}
            </Text>
          ) : null}
          <Row label={t("to")} value={shown.to.join(", ")} />
          <Row
            label={t("amount")}
            value={f.money(shown.amount_due, { currency: invoice.currency })}
          />
          <Row label={t("subject")} value={shown.subject} />
          <Text variant="caption" tone="muted">
            {t("template", { template: shown.template })}
          </Text>
          <View
            testID="reminder-text"
            style={{
              padding: theme.space["3"],
              borderRadius: theme.radius.md,
              backgroundColor: theme.colors.surface.subtle,
            }}
          >
            <Text>{shown.text}</Text>
          </View>
          {refused ? (
            <Text testID="reminder-refused" tone="danger" accessibilityRole="alert">
              {refused}
            </Text>
          ) : null}
        </View>
      )}
    </Sheet>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  const theme = useTheme();
  return (
    <View accessible accessibilityLabel={`${label}, ${value}`} style={{ gap: theme.space["0-5"] }}>
      <Text variant="caption" tone="muted">
        {label}
      </Text>
      <Text>{value}</Text>
    </View>
  );
}
