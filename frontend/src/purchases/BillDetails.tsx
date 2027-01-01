"use client";

/**
 * A bill opened inside the list (Z-03): its lines, totals and dates, and the way to the bill's own
 * page, where it is approved, matched and paid.
 */
import { Button, formatDate, formatMoney, type AppLocale, type TimelineEvent } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useEffect, useState } from "react";

import { DocumentDetails, type DocumentTotal } from "@/components/DocumentDetails";
import { defineMessages, useFormatMessage } from "@/i18n";

import { billsApi, type Bill, type BillRow } from "./api";

const m = defineMessages({
  subtotal: { id: "purchases.billRow.subtotal", defaultMessage: "Subtotal", description: "Total" },
  tax: { id: "purchases.billRow.tax", defaultMessage: "Tax", description: "Total" },
  paid: { id: "purchases.billRow.paid", defaultMessage: "Paid", description: "Total" },
  holdback: {
    id: "purchases.billRow.holdback",
    defaultMessage: "Held back",
    description: "Total: the part of the bill held back until the work is accepted",
  },
  due: { id: "purchases.billRow.due", defaultMessage: "Amount due", description: "Total" },
  dated: {
    id: "purchases.billRow.dated",
    defaultMessage: "Dated",
    description: "Timeline: the bill date",
  },
  dueOn: { id: "purchases.billRow.dueOn", defaultMessage: "Due", description: "Timeline" },
  overdue: {
    id: "purchases.billRow.overdue",
    defaultMessage: "Went overdue",
    description: "Timeline",
  },
  open: {
    id: "purchases.billRow.open",
    defaultMessage: "Open the bill",
    description: "Link to the bill's own page",
  },
});

const OPEN_STATUSES = new Set(["awaiting_payment", "partially_paid"]);

/** Still owed after its due date, on the person's own calendar day. */
export function billOverdue(row: BillRow, today = new Date()): boolean {
  const day = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
  return OPEN_STATUSES.has(row.status) && row.due_date !== null && row.due_date < day;
}

export function BillDetails({ org, row }: Readonly<{ org: string; row: BillRow }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [bill, setBill] = useState<Bill | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let live = true;
    setFailed(false);
    billsApi
      .get(org, row.id)
      .then((result) => {
        if (!live) return;
        if (result.status === 200 && Array.isArray(result.body?.lines)) setBill(result.body);
        else setFailed(true);
      })
      .catch(() => live && setFailed(true));
    return () => {
      live = false;
    };
  }, [org, row.id, attempt]);

  const late = billOverdue(row);
  const events: TimelineEvent[] = [
    ...(row.due_date
      ? [
          {
            id: "due",
            at: row.due_date,
            atLabel: formatDate(row.due_date, { locale }),
            title: fm(late ? m.overdue : m.dueOn),
            tone: late ? ("attention" as const) : ("default" as const),
          },
        ]
      : []),
    { id: "dated", at: row.date, atLabel: formatDate(row.date, { locale }), title: fm(m.dated) },
  ];
  const totals: DocumentTotal[] = bill
    ? [
        { key: "subtotal", label: fm(m.subtotal), amount: bill.subtotal },
        { key: "tax", label: fm(m.tax), amount: bill.tax_total },
        ...(Number(bill.holdback_outstanding) > 0
          ? [{ key: "holdback", label: fm(m.holdback), amount: `-${bill.holdback_outstanding}` }]
          : []),
        ...(Number(bill.amount_paid) > 0
          ? [{ key: "paid", label: fm(m.paid), amount: `-${bill.amount_paid}` }]
          : []),
        { key: "due", label: fm(m.due), amount: bill.amount_due, strong: true },
      ]
    : [];

  return (
    <DocumentDetails
      failed={failed}
      onRetry={() => setAttempt((n) => n + 1)}
      money={(value) => formatMoney(value, { locale })}
      lines={
        bill
          ? bill.lines.map((line) => ({
              id: line.id,
              description: line.description || line.item?.name || "",
              quantity: line.quantity,
              unitPrice: line.unit_price,
              amount: line.net,
            }))
          : null
      }
      totals={totals}
      events={events}
    >
      <Button asChild>
        <Link href={row.url}>{fm(m.open)}</Link>
      </Button>
    </DocumentDetails>
  );
}
