"use client";

/**
 * The revision diff (D-03b-T21): what changed between two revisions, from their snapshots
 * (`GET revisions/<n>/diff?against=m`) — each line **added**, **removed** or **changed** (the
 * changed values highlighted, the old one struck through), its amount difference; the invoice
 * fields that changed; the tax per component; and the total and tax deltas. Colour is never the
 * only cue: the kind of change is written out, old and new values are announced as "was … / now
 * …", and every table has a caption and column headers.
 */
import { Badge, ErrorState, Skeleton, formatDate, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useId, useState, type ReactNode } from "react";

import { useFormatMessage } from "@/i18n";

import { revisionsApi, type DiffLine, type RevisionDiff as Diff } from "./api";
import { plainAmount, signedAmount } from "./format";
import { rm } from "./messages";

const AMOUNT = /^-?\d+(?:\.\d+)?$/;
const DAY = /^\d{4}-\d{2}-\d{2}$/;
const LINE_FIELDS = ["description", "quantity", "unit", "tax_code", "amount"] as const;
const MONEY_FIELDS = new Set(["unit", "amount"]);
const HEADER_MONEY = new Set(["subtotal", "discount_total", "total"]);
const TONES = { added: "success", removed: "danger", changed: "warning" } as const;
const ARROW = "\u2192";

/** `after − before` of two 2-decimal amounts, in cents (no float drift): "-113.00". */
export function difference(after: string | null | undefined, before: string | null | undefined) {
  const cents = (value: string | null | undefined) => Math.round(Number(value ?? 0) * 100);
  return ((cents(after) - cents(before)) / 100).toFixed(2);
}

export interface RevisionDiffProps {
  org: string;
  id: string;
  /** The later revision (101-1 = 1)… */
  revision: number;
  /** …compared with this one (default: the one before). */
  against?: number;
}

export function RevisionDiff({ org, id, revision, against }: Readonly<RevisionDiffProps>) {
  const fm = useFormatMessage();
  const [diff, setDiff] = useState<Diff | "failed" | null>(null);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    let live = true;
    setDiff(null);
    void revisionsApi.diff(org, id, revision, against).then((result) => {
      if (live) setDiff(result.status === 200 && result.body.totals ? result.body : "failed");
    });
    return () => {
      live = false;
    };
  }, [org, id, revision, against, retry]);

  if (diff === null) return <Skeleton className="h-40" />;
  if (diff === "failed") {
    return (
      <ErrorState
        title={fm(rm.diffFailed)}
        retryLabel={fm(rm.retry)}
        onRetry={() => setRetry((n) => n + 1)}
      />
    );
  }
  return <DiffView diff={diff} />;
}

/** The diff itself (no fetching). */
export function DiffView({ diff }: Readonly<{ diff: Diff }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();

  const show = (field: string, value: unknown): string => {
    if (value === null || value === undefined || value === "") return fm(rm.empty);
    const text = String(value);
    if (DAY.test(text)) return formatDate(text, { locale });
    if ((MONEY_FIELDS.has(field) || HEADER_MONEY.has(field)) && AMOUNT.test(text))
      return plainAmount(text, locale);
    return text;
  };

  /** Old → new: the old struck through, both announced. */
  const change = (field: string, before: unknown, after: unknown): ReactNode => {
    const was = show(field, before);
    const now = show(field, after);
    return (
      <span className="inline-flex flex-wrap items-baseline gap-1">
        <del className="text-fg-muted">
          <span className="sr-only">{fm(rm.diffBefore, { value: was })}</span>
          <span aria-hidden="true">{was}</span>
        </del>
        <span aria-hidden="true">{ARROW}</span>
        <ins className="font-semibold no-underline">
          <span className="sr-only">{fm(rm.diffAfter, { value: now })}</span>
          <span aria-hidden="true">{now}</span>
        </ins>
      </span>
    );
  };

  const cell = (
    kind: string,
    field: (typeof LINE_FIELDS)[number],
    a: DiffLine | null,
    b: DiffLine | null,
  ) => {
    const before = a?.[field];
    const after = b?.[field];
    if (kind === "changed" && before !== after) {
      return (
        <td key={field} className="bg-surface-warning-subtle p-2" data-changed={field}>
          {change(field, before, after)}
        </td>
      );
    }
    const value = kind === "removed" ? before : after;
    return (
      <td key={field} className={kind === "removed" ? "p-2 line-through" : "p-2"}>
        {show(field, value)}
      </td>
    );
  };

  const amountDelta = (a: DiffLine | null, b: DiffLine | null) =>
    signedAmount(difference(b?.amount, a?.amount), locale);

  const headers = Object.entries(diff.header);
  const taxes = Object.entries(diff.taxes);
  const nothing = diff.lines.length === 0 && headers.length === 0 && taxes.length === 0;
  const th = "p-2 text-start font-medium text-fg-muted";

  return (
    <section
      aria-labelledby={`${ids}-title`}
      className="flex flex-col gap-4 rounded-md border border-border p-4 text-sm"
      data-revision-diff={`${diff.against_number ?? ""}>${diff.number_display}`}
    >
      <h2 id={`${ids}-title`} className="text-base font-semibold text-fg">
        {fm(rm.diffTitle, {
          before: diff.against_number ?? diff.number_display,
          after: diff.number_display,
        })}
      </h2>
      <p className="font-semibold tabular-nums" data-diff-totals="">
        {fm(rm.diffSummary, {
          total: signedAmount(diff.totals.total.delta, locale),
          tax: signedAmount(diff.totals.tax_total.delta, locale),
        })}
      </p>
      {nothing ? <p className="text-fg-muted">{fm(rm.diffNone)}</p> : null}

      {diff.lines.length ? (
        <div className="overflow-x-auto">
          <table className="w-full" data-diff-lines="">
            <caption className="pb-1 text-start font-semibold text-fg">{fm(rm.diffLines)}</caption>
            <thead>
              <tr className="border-b border-border">
                <th scope="col" className={th}>
                  {fm(rm.diffLine)}
                </th>
                <th scope="col" className={th}>
                  {fm(rm.diffChange)}
                </th>
                <th scope="col" className={th}>
                  {fm(rm.diffDescription)}
                </th>
                <th scope="col" className={th}>
                  {fm(rm.diffQuantity)}
                </th>
                <th scope="col" className={th}>
                  {fm(rm.diffUnit)}
                </th>
                <th scope="col" className={th}>
                  {fm(rm.diffTaxCode)}
                </th>
                <th scope="col" className={th}>
                  {fm(rm.diffAmount)}
                </th>
                <th scope="col" className={`${th} text-end`}>
                  {fm(rm.diffDelta)}
                </th>
              </tr>
            </thead>
            <tbody>
              {diff.lines.map((row) => (
                <tr key={row.line} className="border-b border-border" data-line-change={row.change}>
                  <th scope="row" className="p-2 text-start font-medium tabular-nums">
                    {row.line}
                  </th>
                  <td className="p-2">
                    <Badge tone={TONES[row.change]}>
                      {fm(rm.changeKind, { change: row.change })}
                    </Badge>
                  </td>
                  {LINE_FIELDS.map((field) => cell(row.change, field, row.before, row.after))}
                  <td className="p-2 text-end font-semibold tabular-nums">
                    {amountDelta(row.before, row.after)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      {headers.length ? (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full max-w-xl" data-diff-header="">
            <caption className="pb-1 text-start font-semibold text-fg">
              {fm(rm.diffDetails)}
            </caption>
            <thead>
              <tr className="border-b border-border">
                <th scope="col" className={th}>
                  {fm(rm.diffField)}
                </th>
                <th scope="col" className={th}>
                  {fm(rm.diffWas)}
                </th>
                <th scope="col" className={th}>
                  {fm(rm.diffNow)}
                </th>
              </tr>
            </thead>
            <tbody>
              {headers.map(([field, value]) => (
                <tr key={field} className="border-b border-border">
                  <th scope="row" className="p-2 text-start font-medium">
                    {fm(rm.field, { field })}
                  </th>
                  <td className="p-2 text-fg-muted">{show(field, value.before)}</td>
                  <td className="p-2 font-semibold">{show(field, value.after)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      {taxes.length ? (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full max-w-xl" data-diff-taxes="">
            <caption className="pb-1 text-start font-semibold text-fg">{fm(rm.diffTaxes)}</caption>
            <thead>
              <tr className="border-b border-border">
                <th scope="col" className={th}>
                  {fm(rm.diffTaxCode)}
                </th>
                <th scope="col" className={th}>
                  {fm(rm.diffWas)}
                </th>
                <th scope="col" className={th}>
                  {fm(rm.diffNow)}
                </th>
                <th scope="col" className={`${th} text-end`}>
                  {fm(rm.diffDelta)}
                </th>
              </tr>
            </thead>
            <tbody>
              {taxes.map(([key, value]) => (
                <tr key={key} className="border-b border-border">
                  <th scope="row" className="p-2 text-start font-medium">
                    {value.name ?? key.toUpperCase()}
                  </th>
                  <td className="p-2 tabular-nums">{show("amount", value.before ?? "0")}</td>
                  <td className="p-2 tabular-nums">{show("amount", value.after ?? "0")}</td>
                  <td className="p-2 text-end font-semibold tabular-nums">
                    {signedAmount(difference(value.after, value.before), locale)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </section>
  );
}
