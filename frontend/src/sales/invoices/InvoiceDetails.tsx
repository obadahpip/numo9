"use client";

/**
 * An invoice opened inside the list (Z-03): its lines, totals, history and the actions used most.
 * Everything else (edit, credit, reminders, posting) is on the invoice's own page. Sending runs
 * the same background job as the bulk bar, for this one invoice.
 */
import {
  Button,
  CheckIcon,
  IconSwap,
  SendIcon,
  formatDate,
  formatMoney,
  type AppLocale,
  type TimelineEvent,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useEffect, useState } from "react";

import { DocumentDetails, type DocumentTotal } from "@/components/DocumentDetails";
import { defineMessages, useFormatMessage } from "@/i18n";
import { Can } from "@/org/Can";

import { invoiceActions } from "./actionMatrix";
import { invoicesApi, type Invoice, type InvoiceListRow } from "./api";
import { useBulkJob } from "./BulkActions";
import { im } from "./messages";

const m = defineMessages({
  subtotal: { id: "sales.invoiceRow.subtotal", defaultMessage: "Subtotal", description: "Total" },
  tax: { id: "sales.invoiceRow.tax", defaultMessage: "Tax", description: "Total" },
  paid: { id: "sales.invoiceRow.paid", defaultMessage: "Paid", description: "Total" },
  due: { id: "sales.invoiceRow.due", defaultMessage: "Amount due", description: "Total" },
  created: {
    id: "sales.invoiceRow.created",
    defaultMessage: "Dated",
    description: "Timeline: the invoice date",
  },
  approved: {
    id: "sales.invoiceRow.approved",
    defaultMessage: "Approved and posted",
    description: "Timeline",
  },
  emailed: {
    id: "sales.invoiceRow.emailed",
    defaultMessage: "Emailed to the customer",
    description: "Timeline",
  },
  overdue: {
    id: "sales.invoiceRow.overdue",
    defaultMessage: "Went overdue",
    description: "Timeline",
  },
  dueOn: { id: "sales.invoiceRow.dueOn", defaultMessage: "Due", description: "Timeline" },
  voided: { id: "sales.invoiceRow.voided", defaultMessage: "Voided", description: "Timeline" },
  open: {
    id: "sales.invoiceRow.open",
    defaultMessage: "Open the invoice",
    description: "Link to the invoice's own page",
  },
  send: {
    id: "sales.invoiceRow.send",
    defaultMessage: "Send by email",
    description: "Button: email the invoice to the customer",
  },
  sendAgain: {
    id: "sales.invoiceRow.sendAgain",
    defaultMessage: "Send again",
    description: "Button: email an overdue or sent invoice to the customer again",
  },
  sending: { id: "sales.invoiceRow.sending", defaultMessage: "Sending…", description: "Button" },
  sent: { id: "sales.invoiceRow.sent", defaultMessage: "Sent", description: "Button, done" },
});

/** What happened to the invoice, newest first. */
export function invoiceHistory(
  invoice: Invoice,
  overdue: boolean,
  fm: ReturnType<typeof useFormatMessage>,
  locale: AppLocale,
): TimelineEvent[] {
  const event = (
    id: string,
    at: string | null,
    title: string,
    tone: TimelineEvent["tone"] = "default",
  ): TimelineEvent[] =>
    at
      ? [
          {
            id,
            at,
            title,
            // a calendar date as it is; a moment as the day it fell on in Canada
            atLabel: formatDate(at.length > 10 ? new Date(at) : at, { locale }),
            tone,
          },
        ]
      : [];
  return [
    ...event("voided", invoice.voided_at, fm(m.voided), "attention"),
    ...event(
      "due",
      invoice.due_date,
      fm(overdue ? m.overdue : m.dueOn),
      overdue ? "attention" : "default",
    ),
    ...event("sent", invoice.sent_at, fm(m.emailed)),
    ...event("approved", invoice.approved_at, fm(m.approved)),
    ...(invoice.approved_at ? [] : event("dated", invoice.date, fm(m.created))),
  ].sort((a, b) => b.at.slice(0, 10).localeCompare(a.at.slice(0, 10)));
}

export function InvoiceDetails({
  org,
  row,
  onChanged,
}: Readonly<{ org: string; row: InvoiceListRow; onChanged?: () => void }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [invoice, setInvoice] = useState<Invoice | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [refusal, setRefusal] = useState("");
  const [copying, setCopying] = useState(false);
  const sending = useBulkJob(org, () => undefined);

  useEffect(() => {
    let live = true;
    setFailed(false);
    invoicesApi
      .get(org, row.id)
      .then((result) => {
        if (!live) return;
        if (result.status === 200 && Array.isArray(result.body?.lines)) setInvoice(result.body);
        else setFailed(true);
      })
      .catch(() => live && setFailed(true));
    return () => {
      live = false;
    };
  }, [org, row.id, attempt]);

  const actions = invoiceActions(row.status);
  const job = sending.job;
  const running = job !== null && job.status !== "completed";
  const sent = job?.status === "completed" && job.counts.succeeded > 0;
  const problem =
    refusal ||
    sending.error ||
    (job?.status === "completed" && !sent ? (job.rows[0]?.message ?? "") : "");

  const copy = async () => {
    setCopying(true);
    setRefusal("");
    const result = await invoicesApi.copy(org, row.id, "invoice");
    if (result.status === 201 && "id" in result.body) {
      window.location.assign(`/o/${org}/sales/invoices/${result.body.id}`);
      return;
    }
    setCopying(false);
    setRefusal((result.body as { detail?: string } | null)?.detail ?? "");
  };

  const totals: DocumentTotal[] = invoice
    ? [
        { key: "subtotal", label: fm(m.subtotal), amount: invoice.subtotal },
        ...(invoice.taxes?.length
          ? invoice.taxes.map((tax) => ({ key: tax.key, label: tax.name, amount: tax.amount }))
          : [{ key: "tax", label: fm(m.tax), amount: invoice.tax_total }]),
        ...(Number(invoice.amount_paid) > 0
          ? [{ key: "paid", label: fm(m.paid), amount: `-${invoice.amount_paid}` }]
          : []),
        { key: "due", label: fm(m.due), amount: invoice.amount_due, strong: true },
      ]
    : [];

  return (
    <DocumentDetails
      failed={failed}
      onRetry={() => setAttempt((n) => n + 1)}
      money={(value) => formatMoney(value, { locale })}
      lines={
        invoice
          ? invoice.lines.map((line) => ({
              id: line.id,
              description: line.description || line.item?.name || "",
              quantity: line.quantity,
              unitPrice: line.unit_price,
              amount: line.net,
            }))
          : null
      }
      totals={totals}
      events={invoice ? invoiceHistory(invoice, row.overdue, fm, locale) : []}
    >
      <Button asChild>
        <Link href={row.url}>{fm(m.open)}</Link>
      </Button>
      {invoice && actions.includes("pdf") ? (
        <Button asChild>
          <a href={invoice.pdf} target="_blank" rel="noreferrer">
            {fm(im.pdf)}
          </a>
        </Button>
      ) : null}
      {actions.includes("copy") ? (
        <Can org={org} permission="sales.invoices.write">
          <Button disabled={copying} onClick={() => void copy()}>
            {fm(im.copy)}
          </Button>
        </Can>
      ) : null}
      {problem ? (
        <p role="alert" className="text-sm text-fg-danger">
          {problem}
        </p>
      ) : null}
      {actions.includes("email") ? (
        <Can org={org} permission="sales.invoices.write">
          <Button
            variant="primary"
            className="ms-auto min-w-44"
            disabled={sent || running}
            data-send-invoice={sent ? "sent" : running ? "sending" : "ready"}
            onClick={() => void sending.start("send", [row.id]).then(onChanged)}
          >
            <IconSwap on={sent} from={<SendIcon />} to={<CheckIcon />} />
            <span aria-live="polite">
              {fm(
                sent
                  ? m.sent
                  : running
                    ? m.sending
                    : row.overdue || row.status === "sent"
                      ? m.sendAgain
                      : m.send,
              )}
            </span>
          </Button>
        </Can>
      ) : null}
    </DocumentDetails>
  );
}
