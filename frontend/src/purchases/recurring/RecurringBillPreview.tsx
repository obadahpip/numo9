"use client";

/**
 * "Preview next bill" (E-03-T08): the next bill of a saved template — or the one of any of its
 * next dates — exactly as the generator will make it (built by the server with the generator's
 * own code and thrown away): the supplier invoice number it will get, the placeholders resolved,
 * the due date, and a date that would be skipped says why. The recurring invoice preview, supplier
 * side.
 */
import { Skeleton, formatDate, formatMoney, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { recurringBillsApi, type RecurringBillPreview as Preview } from "./api";
import { rbm } from "./messages";

export function RecurringBillPreview({
  org,
  id,
  refresh = 0,
}: Readonly<{ org: string; id: string; refresh?: number }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [date, setDate] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let current = true;
    setFailed(false);
    void recurringBillsApi
      .preview(org, id, date || undefined)
      .then((r) => {
        if (!current) return;
        if (r.status === 200) setPreview(r.body);
        else setFailed(true);
      })
      .catch(() => current && setFailed(true));
    return () => {
      current = false;
    };
  }, [org, id, date, refresh]);

  const money = (amount: string) => formatMoney(amount, { locale });
  const bill = preview?.bill ?? null;

  return (
    <section
      aria-labelledby={`${ids}-title`}
      className="flex flex-col gap-3 rounded-md border border-border p-4"
      data-recurring-preview=""
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id={`${ids}-title`} className="text-base font-semibold text-fg">
          {fm(rbm.previewTitle)}
        </h2>
        {preview && preview.dates.length ? (
          <label className="flex items-center gap-2 text-sm text-fg">
            {fm(rbm.previewDate)}
            <select
              value={date || bill?.date || ""}
              onChange={(e) => setDate(e.target.value)}
              className="min-h-touch-target rounded-md border border-border bg-surface px-2 text-sm text-fg"
            >
              {preview.dates.map((day) => (
                <option key={day} value={day}>
                  {formatDate(day, { locale })}
                </option>
              ))}
            </select>
          </label>
        ) : null}
      </div>
      {failed ? (
        <p role="alert" className="text-sm text-fg-danger">
          {fm(rbm.previewFailed)}
        </p>
      ) : preview === null ? (
        <Skeleton className="h-40" />
      ) : bill === null ? (
        <p className="text-sm text-fg-muted">{fm(rbm.previewNone)}</p>
      ) : (
        <>
          {bill.skip ? (
            <p role="alert" className="text-sm text-fg-warning" data-preview-skip="">
              {fm(rbm.previewSkipped, { reason: bill.skip.message })}
            </p>
          ) : null}
          <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-sm">
            <dt className="text-fg-muted">{fm(rbm.supplier)}</dt>
            <dd>{bill.supplier.name}</dd>
            <dt className="text-fg-muted">{fm(rbm.invoiceNo)}</dt>
            <dd data-preview-invoice-no="">{bill.supplier_invoice_no}</dd>
            <dt className="text-fg-muted">{fm(rbm.previewBillDate)}</dt>
            <dd data-preview-date="">{formatDate(bill.date, { locale })}</dd>
            <dt className="text-fg-muted">{fm(rbm.previewDue)}</dt>
            <dd>{bill.due_date ? formatDate(bill.due_date, { locale }) : ""}</dd>
            <dt className="text-fg-muted">{fm(rbm.reference)}</dt>
            <dd data-preview-reference="">{bill.reference}</dd>
            <dt className="text-fg-muted">{fm(rbm.previewPeriod)}</dt>
            <dd>
              {fm(rbm.previewPeriodValue, {
                start: formatDate(bill.period.start, { locale }),
                end: formatDate(bill.period.end, { locale }),
              })}
            </dd>
          </dl>
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-sm" data-preview-lines="">
              <caption className="sr-only">{fm(rbm.previewLines)}</caption>
              <thead>
                <tr className="text-xs text-fg-muted">
                  <th scope="col" className="py-1 text-start">
                    {fm(rbm.previewDescription)}
                  </th>
                  <th scope="col" className="py-1 text-end">
                    {fm(rbm.previewAmount)}
                  </th>
                </tr>
              </thead>
              <tbody>
                {bill.lines.map((line) => (
                  <tr key={line.position} className="border-t border-border">
                    <td className="py-1">{line.description}</td>
                    <td className="py-1 text-end tabular-nums">{money(line.net)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-sm tabular-nums">
            <dt className="text-fg-muted">{fm(rbm.previewTax)}</dt>
            <dd className="text-end">{money(bill.tax_total)}</dd>
            <dt className="font-semibold text-fg">{fm(rbm.previewTotal)}</dt>
            <dd className="text-end font-semibold" data-preview-total="">
              {money(bill.total)}
            </dd>
          </dl>
        </>
      )}
    </section>
  );
}
