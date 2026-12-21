"use client";

import {
  Badge,
  Button,
  EmptyState,
  Input,
  formatDate,
  formatMoney,
  todayIn,
  type AppLocale,
  type IsoDate,
} from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { defineMessages, useFormatMessage } from "@/i18n";

import {
  listRevaluations,
  postRevaluation,
  previewRevaluation,
  type FieldErrors,
  type Revaluation,
  type RevaluationPreview,
  type RevaluationRow,
} from "./api";

/**
 * R-02-T10 — the unrealised exchange revaluation wizard (Settings → Currencies → Revalue):
 * 1. choose the date (the last day of the previous month by default);
 * 2. preview — every open foreign receivable, payable and bank balance at the rate of that day,
 *    with the CAD it carries, the CAD it is worth and the adjustment, the total and the day the
 *    journal reverses itself;
 * 3. one click posts exactly the previewed rows; the result names the journal and its
 *    automatic reversal. Past revaluations are listed below.
 */
const m = defineMessages({
  title: {
    id: "currencies.revaluation.title",
    defaultMessage: "Revalue foreign balances",
    description: "Page heading of the exchange revaluation wizard (R-02-T10)",
  },
  intro: {
    id: "currencies.revaluation.intro",
    defaultMessage:
      "At a period end, restate open foreign-currency invoices, bills and bank balances at that day's rate. The unrealised gain or loss posts as an adjusting journal that reverses itself on the first day of the next period.",
    description: "Text under the heading",
  },
  back: {
    id: "currencies.revaluation.back",
    defaultMessage: "Back to Currencies",
    description: "Link back to the currencies settings",
  },
  stepDate: {
    id: "currencies.revaluation.stepDate",
    defaultMessage: "1. Choose the date",
    description: "Wizard step heading",
  },
  date: {
    id: "currencies.revaluation.date",
    defaultMessage: "Revaluation date",
    description: "Date field label",
  },
  preview: {
    id: "currencies.revaluation.preview",
    defaultMessage: "Preview",
    description: "Button: compute the revaluation for the date",
  },
  stepPreview: {
    id: "currencies.revaluation.stepPreview",
    defaultMessage: "2. Review the preview",
    description: "Wizard step heading",
  },
  tableLabel: {
    id: "currencies.revaluation.tableLabel",
    defaultMessage: "Revaluation at {date}",
    description: "Accessible name of the preview table",
  },
  colItem: { id: "currencies.revaluation.colItem", defaultMessage: "Item", description: "Column" },
  colForeign: {
    id: "currencies.revaluation.colForeign",
    defaultMessage: "Open balance",
    description: "Column: the balance in its currency",
  },
  colCarried: {
    id: "currencies.revaluation.colCarried",
    defaultMessage: "Booked at",
    description: "Column: the CAD the balance carries in the ledger",
  },
  colRate: { id: "currencies.revaluation.colRate", defaultMessage: "Rate", description: "Column" },
  colRevalued: {
    id: "currencies.revaluation.colRevalued",
    defaultMessage: "Worth today",
    description: "Column: the CAD the balance is worth at the rate of the date",
  },
  colAdjustment: {
    id: "currencies.revaluation.colAdjustment",
    defaultMessage: "Gain or loss",
    description: "Column: the unrealised adjustment",
  },
  receivable: {
    id: "currencies.revaluation.receivable",
    defaultMessage: "Receivable",
    description: "Row kind: money a customer owes",
  },
  payable: {
    id: "currencies.revaluation.payable",
    defaultMessage: "Payable",
    description: "Row kind: money owed to a supplier",
  },
  bank: {
    id: "currencies.revaluation.bank",
    defaultMessage: "Bank",
    description: "Row kind: a foreign-currency bank account",
  },
  rowDetail: {
    id: "currencies.revaluation.rowDetail",
    defaultMessage: "{kind} · {code} {name}",
    description: "Under a row: its kind (receivable, payable, bank) and its ledger account",
  },
  total: {
    id: "currencies.revaluation.total",
    defaultMessage: "Net unrealised gain or loss",
    description: "Footer row label",
  },
  gain: {
    id: "currencies.revaluation.gain",
    defaultMessage: "Gain",
    description: "Badge: a positive adjustment",
  },
  loss: {
    id: "currencies.revaluation.loss",
    defaultMessage: "Loss",
    description: "Badge: a negative adjustment",
  },
  reverses: {
    id: "currencies.revaluation.reverses",
    defaultMessage: "The journal reverses itself on {date}.",
    description: "Note under the preview",
  },
  nothing: {
    id: "currencies.revaluation.nothing",
    defaultMessage: "Nothing to revalue on {date}",
    description: "Empty state: no open foreign balance changed",
  },
  nothingBody: {
    id: "currencies.revaluation.nothingBody",
    defaultMessage: "Every open foreign-currency balance is already at that day's rate.",
    description: "Empty state body",
  },
  already: {
    id: "currencies.revaluation.already",
    defaultMessage: "This date is already revalued.",
    description: "Notice when the date has a posted revaluation",
  },
  post: {
    id: "currencies.revaluation.post",
    defaultMessage: "Post revaluation",
    description: "Button: post the previewed revaluation",
  },
  posting: {
    id: "currencies.revaluation.posting",
    defaultMessage: "Posting…",
    description: "Button while posting",
  },
  posted: {
    id: "currencies.revaluation.posted",
    defaultMessage: "Posted journal {number}: net {total}. It reverses itself on {date}.",
    description: "Result after posting",
  },
  openJournal: {
    id: "currencies.revaluation.openJournal",
    defaultMessage: "Open the journal",
    description: "Link to the posted journal",
  },
  history: {
    id: "currencies.revaluation.history",
    defaultMessage: "Past revaluations",
    description: "Section heading",
  },
  historyLabel: {
    id: "currencies.revaluation.historyLabel",
    defaultMessage: "Past revaluations by date",
    description: "Accessible name of the history table",
  },
  colDate: { id: "currencies.revaluation.colDate", defaultMessage: "Date", description: "Column" },
  colJournal: {
    id: "currencies.revaluation.colJournal",
    defaultMessage: "Journal",
    description: "Column",
  },
  colStatus: {
    id: "currencies.revaluation.colStatus",
    defaultMessage: "Status",
    description: "Column",
  },
  statusPosted: {
    id: "currencies.revaluation.statusPosted",
    defaultMessage: "Reverses on {date}",
    description: "Status of a revaluation waiting for its reversal",
  },
  statusReversed: {
    id: "currencies.revaluation.statusReversed",
    defaultMessage: "Reversed on {date}",
    description: "Status of a reversed revaluation",
  },
  failed: {
    id: "currencies.revaluation.failed",
    defaultMessage: "The revaluation couldn't be computed or posted: {reason}",
    description: "Error message",
  },
});

function lastMonthEnd(today: string): string {
  const first = new Date(`${today.slice(0, 8)}01T00:00:00Z`);
  first.setUTCDate(0);
  return first.toISOString().slice(0, 10);
}

function reasonOf(body: FieldErrors | unknown): string {
  if (body && typeof body === "object") {
    const detail = (body as Record<string, unknown>).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail) && typeof detail[0] === "string") return detail[0];
    const date = (body as Record<string, unknown>).date;
    if (Array.isArray(date) && typeof date[0] === "string") return date[0];
  }
  return "";
}

export function RevaluationWizard({ org, canPost }: Readonly<{ org: string; canPost: boolean }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [date, setDate] = useState(() => lastMonthEnd(todayIn("America/Toronto")));
  const [preview, setPreview] = useState<RevaluationPreview | null>(null);
  const [result, setResult] = useState<Revaluation | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [history, setHistory] = useState<Revaluation[]>([]);

  const day = useCallback((iso: string) => formatDate(iso as IsoDate, { locale }), [locale]);
  const cad = useCallback(
    (amount: string) => formatMoney(amount, { locale, currency: "CAD" }),
    [locale],
  );
  const kinds: Record<RevaluationRow["kind"], string> = {
    receivable: fm(m.receivable),
    payable: fm(m.payable),
    bank: fm(m.bank),
  };

  const loadHistory = useCallback(async () => {
    const answer = await listRevaluations(org);
    if (answer.status === 200) setHistory(answer.body.results);
  }, [org]);
  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  const runPreview = async () => {
    setError("");
    setResult(null);
    setBusy(true);
    const answer = await previewRevaluation(org, date);
    setBusy(false);
    if (answer.status === 200) setPreview(answer.body as RevaluationPreview);
    else {
      setPreview(null);
      setError(fm(m.failed, { reason: reasonOf(answer.body) }));
    }
  };

  const post = async () => {
    if (!preview) return;
    setError("");
    setBusy(true);
    const answer = await postRevaluation(org, preview.date);
    setBusy(false);
    if (answer.status === 201) {
      setResult(answer.body as Revaluation);
      setPreview(null);
      void loadHistory();
    } else setError(fm(m.failed, { reason: reasonOf(answer.body) }));
  };

  return (
    <div className="flex flex-col gap-8" data-revaluation-wizard="">
      <header className="flex max-w-3xl flex-col gap-2">
        <Link
          href={`/o/${org}/settings/currencies`}
          className="text-sm text-fg-link hover:underline"
        >
          {fm(m.back)}
        </Link>
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(m.title)}</h1>
        <p className="max-w-3xl text-sm text-fg-muted">{fm(m.intro)}</p>
      </header>

      <section aria-labelledby="revaluation-date" className="flex max-w-3xl flex-col gap-3">
        <h2 id="revaluation-date" className="text-lg font-semibold">
          {fm(m.stepDate)}
        </h2>
        <div className="flex items-end gap-3">
          <label className="flex flex-col gap-1 text-sm font-medium">
            {fm(m.date)}
            <Input
              type="date"
              value={date}
              onChange={(event) => setDate(event.target.value)}
              data-revaluation-date=""
            />
          </label>
          <Button onClick={() => void runPreview()} disabled={busy || !date}>
            {fm(m.preview)}
          </Button>
        </div>
      </section>

      <p role="status" aria-live="polite" className="max-w-3xl" data-revaluation-status="">
        {result
          ? fm(m.posted, {
              number: result.journal.number ?? "",
              total: cad(result.total),
              date: day(result.reverse_on),
            })
          : ""}
      </p>
      {result ? (
        <Link href={result.journal.url} className="text-fg-link hover:underline">
          {fm(m.openJournal)}
        </Link>
      ) : null}
      {error ? (
        <p role="alert" className="max-w-3xl text-fg-danger">
          {error}
        </p>
      ) : null}

      {preview ? (
        <section aria-labelledby="revaluation-preview" className="flex flex-col gap-3">
          <h2 id="revaluation-preview" className="text-lg font-semibold">
            {fm(m.stepPreview)}
          </h2>
          {preview.rows.length === 0 ? (
            <EmptyState
              title={fm(m.nothing, { date: day(preview.date) })}
              body={fm(m.nothingBody)}
            />
          ) : (
            <>
              <PreviewTable
                preview={preview}
                label={fm(m.tableLabel, { date: day(preview.date) })}
                kinds={kinds}
                cad={cad}
                locale={locale}
              />
              <p className="text-sm text-fg-muted">
                {fm(m.reverses, { date: day(preview.reverse_on) })}
              </p>
              {preview.posted ? (
                <p className="text-sm font-medium">{fm(m.already)}</p>
              ) : canPost ? (
                <div>
                  <Button onClick={() => void post()} disabled={busy}>
                    {busy ? fm(m.posting) : fm(m.post)}
                  </Button>
                </div>
              ) : null}
            </>
          )}
        </section>
      ) : null}

      {history.length ? (
        <section aria-labelledby="revaluation-history" className="flex max-w-3xl flex-col gap-3">
          <h2 id="revaluation-history" className="text-lg font-semibold">
            {fm(m.history)}
          </h2>
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-sm" aria-label={fm(m.historyLabel)}>
              <thead>
                <tr className="border-b border-border text-start text-fg-muted">
                  <th scope="col" className="py-2 text-start font-medium">
                    {fm(m.colDate)}
                  </th>
                  <th scope="col" className="py-2 text-end font-medium">
                    {fm(m.colAdjustment)}
                  </th>
                  <th scope="col" className="py-2 text-start font-medium">
                    {fm(m.colJournal)}
                  </th>
                  <th scope="col" className="py-2 text-start font-medium">
                    {fm(m.colStatus)}
                  </th>
                </tr>
              </thead>
              <tbody>
                {history.map((row) => (
                  <tr key={row.id} className="border-b border-border" data-revaluation={row.date}>
                    <th scope="row" className="py-2 text-start font-normal">
                      {day(row.date)}
                    </th>
                    <td className="py-2 text-end tabular-nums">{cad(row.total)}</td>
                    <td className="py-2">
                      <Link href={row.journal.url} className="text-fg-link hover:underline">
                        {row.journal.number ?? fm(m.openJournal)}
                      </Link>
                    </td>
                    <td className="py-2">
                      {row.status === "reversed" && row.reversed_on
                        ? fm(m.statusReversed, { date: day(row.reversed_on) })
                        : fm(m.statusPosted, { date: day(row.reverse_on) })}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}
    </div>
  );
}

function PreviewTable({
  preview,
  label,
  kinds,
  cad,
  locale,
}: Readonly<{
  preview: RevaluationPreview;
  label: string;
  kinds: Record<RevaluationRow["kind"], string>;
  cad: (amount: string) => string;
  locale: AppLocale;
}>) {
  const fm = useFormatMessage();
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm" aria-label={label} data-revaluation-preview="">
        <thead>
          <tr className="border-b border-border text-fg-muted">
            <th scope="col" className="py-2 text-start font-medium">
              {fm(m.colItem)}
            </th>
            <th scope="col" className="py-2 text-end font-medium">
              {fm(m.colForeign)}
            </th>
            <th scope="col" className="py-2 text-end font-medium">
              {fm(m.colCarried)}
            </th>
            <th scope="col" className="py-2 text-end font-medium">
              {fm(m.colRate)}
            </th>
            <th scope="col" className="py-2 text-end font-medium">
              {fm(m.colRevalued)}
            </th>
            <th scope="col" className="py-2 text-end font-medium">
              {fm(m.colAdjustment)}
            </th>
          </tr>
        </thead>
        <tbody>
          {preview.rows.map((row) => {
            const negative = row.adjustment.startsWith("-");
            return (
              <tr
                key={`${row.kind}-${row.account.id}-${row.contact?.id ?? ""}-${row.currency}`}
                className="border-b border-border"
                data-revaluation-row={row.kind}
              >
                <th scope="row" className="py-2 text-start font-normal">
                  <span className="block font-medium">
                    {row.contact ? row.contact.name : row.account.name}
                  </span>
                  <span className="block text-xs text-fg-muted">
                    {fm(m.rowDetail, {
                      kind: kinds[row.kind],
                      code: row.account.code,
                      name: row.account.name,
                    })}
                  </span>
                </th>
                <td className="py-2 text-end tabular-nums">
                  {formatMoney(row.foreign_balance, { locale, currency: row.currency })}
                </td>
                <td className="py-2 text-end tabular-nums">{cad(row.carried)}</td>
                <td className="py-2 text-end tabular-nums">{row.rate}</td>
                <td className="py-2 text-end tabular-nums">{cad(row.revalued)}</td>
                <td className="py-2 text-end tabular-nums">
                  <span className="inline-flex items-center gap-2">
                    {cad(row.adjustment)}
                    <Badge tone={negative ? "danger" : "success"}>
                      {fm(negative ? m.loss : m.gain)}
                    </Badge>
                  </span>
                </td>
              </tr>
            );
          })}
        </tbody>
        <tfoot>
          <tr>
            <th scope="row" colSpan={5} className="py-2 text-start font-semibold">
              {fm(m.total)}
            </th>
            <td className="py-2 text-end font-semibold tabular-nums" data-revaluation-total="">
              {cad(preview.total)}
            </td>
          </tr>
        </tfoot>
      </table>
    </div>
  );
}
