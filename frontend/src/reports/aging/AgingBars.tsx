"use client";

/**
 * Aging by contact (K-03-T07): under the aged receivables / payables summary, one bucket bar per
 * contact (the buckets' share of what it owes, youngest to oldest in one darkening ink — the
 * overview pages' aging fills), the contact's total, a link to its statement (B-02, the
 * contact's Statements tab) and — receivables — a checkbox per customer for the bulk action
 * **Send statements**, which queues one outstanding statement run for the customers chosen.
 */
import { AGING_STEPS, Button, Checkbox, formatMoney, type AppLocale } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useMemo, useState } from "react";

import { useFormatMessage } from "@/i18n";

import type { ReportBody } from "../api";
import { agingApi } from "./api";
import { am } from "./messages";

export const AGING_SUMMARIES = new Set(["aged_receivables_summary", "aged_payables_summary"]);

interface ContactAging {
  id: string;
  name: string;
  buckets: { key: string; label: string; amount: number }[];
  total: string;
}

export function contactsOf(body: ReportBody): ContactAging[] {
  const buckets = body.columns.filter((c) => c.key !== "total");
  return body.rows
    .filter((row) => row.key.startsWith("contact:"))
    .map((row) => ({
      id: row.key.slice("contact:".length),
      name: row.label,
      buckets: buckets.map((column, i) => ({
        key: column.key,
        label: column.label,
        amount: Number(row.values[i] ?? 0),
      })),
      total: row.values[buckets.length] ?? "0.00",
    }));
}

export function statementHref(org: string, contact: string): string {
  return `/o/${org}/contacts/${contact}?tab=statements`;
}

export function AgingBars({
  org,
  reportId,
  body,
}: {
  org: string;
  reportId: string;
  body: ReportBody;
}) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const contacts = useMemo(() => contactsOf(body), [body]);
  const receivables = reportId.startsWith("aged_receivables");
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);

  const toggle = (id: string, on: boolean) =>
    setChosen((prev) => {
      const next = new Set(prev);
      if (on) next.add(id);
      else next.delete(id);
      return next;
    });
  const all = contacts.length > 0 && contacts.every((c) => chosen.has(c.id));

  const send = async () => {
    setSending(true);
    setStatus("");
    setError("");
    const asOf = typeof body.params.as_of === "string" ? body.params.as_of : undefined;
    const result = await agingApi.sendStatements(org, { contacts: [...chosen], as_of: asOf });
    setSending(false);
    if (result.status === 202) {
      setStatus(fm(am.queued, { count: result.body.contacts }));
      setChosen(new Set());
    } else {
      setError(fm(am.sendFailed, { reason: result.body?.detail ?? "" }));
    }
  };

  return (
    <section
      aria-labelledby="aging-contacts-title"
      className="flex flex-col gap-3 rounded-lg border border-border bg-surface p-4"
      data-aging-contacts=""
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="aging-contacts-title" className="text-base font-semibold text-fg">
          {fm(am.contacts, { side: receivables ? "receivables" : "payables" })}
        </h2>
        {receivables && contacts.length > 0 ? (
          <div className="flex flex-wrap items-center gap-3">
            <Checkbox
              label={fm(am.selectAll)}
              checked={all ? true : chosen.size > 0 ? "indeterminate" : false}
              onCheckedChange={(on) =>
                setChosen(on === true ? new Set(contacts.map((c) => c.id)) : new Set())
              }
            />
            <Button
              size="sm"
              variant="primary"
              disabled={chosen.size === 0 || sending}
              onClick={() => void send()}
            >
              {fm(am.sendStatements, { count: chosen.size })}
            </Button>
          </div>
        ) : null}
      </div>
      <p role="status" className="text-sm text-fg">
        {status}
      </p>
      {error ? (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
      {contacts.length === 0 ? (
        <p className="text-sm text-fg-muted">{fm(am.nothingOwed)}</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {contacts.map((contact) => {
            const owed = contact.buckets.reduce((sum, b) => sum + Math.max(0, b.amount), 0);
            const total = formatMoney(contact.total, { locale });
            return (
              <li
                key={contact.id}
                data-aging-contact={contact.id}
                className="grid grid-cols-[auto_minmax(8rem,14rem)_1fr_auto_auto] items-center gap-3 text-sm"
              >
                {receivables ? (
                  <Checkbox
                    aria-label={fm(am.select, { contact: contact.name })}
                    checked={chosen.has(contact.id)}
                    onCheckedChange={(on) => toggle(contact.id, on === true)}
                  />
                ) : (
                  <span />
                )}
                <span className="truncate text-fg">{contact.name}</span>
                <div
                  role="img"
                  aria-label={fm(am.bar, { contact: contact.name, total })}
                  className="flex h-3 w-full gap-0.5 overflow-hidden rounded bg-surface-muted"
                >
                  {owed > 0
                    ? contact.buckets.map((bucket, i) =>
                        bucket.amount > 0 ? (
                          <span
                            key={bucket.key}
                            data-bucket={bucket.key}
                            className="h-full"
                            style={{
                              width: `${(bucket.amount / owed) * 100}%`,
                              background: AGING_STEPS[Math.min(i, AGING_STEPS.length - 1)],
                            }}
                          />
                        ) : null,
                      )
                    : null}
                </div>
                <span className="text-end text-fg tabular-nums">{total}</span>
                <Link
                  href={statementHref(org, contact.id)}
                  aria-label={fm(am.statementFor, { contact: contact.name })}
                  className="text-fg-accent underline"
                >
                  {fm(am.statement)}
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
