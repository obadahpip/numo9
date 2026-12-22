"use client";

/**
 * The live five-year schedule preview (I-01-T17, wireframe i01-118) beside the asset form: book
 * amortization and net book value next to CCA and UCC per fiscal year (`POST
 * assets/schedule-preview`, the I-01-T09 pure calculation). States: calculating (live region),
 * "can't calculate yet" naming the missing fields per book, error.
 */
import { formatDate, formatMoney, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";

import { useFormatMessage } from "@/i18n";

import type { SchedulePreview as Preview } from "./api";
import { afm } from "./formMessages";

export type PreviewState =
  | { kind: "idle" }
  | { kind: "loading"; last: Preview | null }
  | { kind: "ready"; data: Preview }
  | { kind: "failed" };

export function SchedulePreview({ state }: Readonly<{ state: PreviewState }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const data = state.kind === "ready" ? state.data : state.kind === "loading" ? state.last : null;
  const money = (value: string | null) =>
    value === null ? fm(afm.emptyCell) : formatMoney(value, { locale });
  const missing = data
    ? [...new Set([...(data.problems.book ?? []), ...(data.problems.tax ?? [])])]
    : [];
  return (
    <section
      aria-labelledby="asset-preview-title"
      className="flex flex-col gap-2 rounded-md border border-border p-3"
      data-schedule-preview={state.kind}
    >
      <h2 id="asset-preview-title" className="font-semibold text-fg">
        {fm(afm.previewTitle)}
      </h2>
      <p role="status" className="text-xs text-fg-muted">
        {state.kind === "loading" ? fm(afm.calculating) : ""}
      </p>
      {state.kind === "failed" ? (
        <p className="text-sm text-fg-danger">{fm(afm.previewFailed)}</p>
      ) : null}
      {missing.length ? (
        <p className="text-sm text-fg" data-cant-calculate="">
          {fm(afm.cantCalculate, {
            fields: missing.map((field) => fm(afm.missingField, { field })).join(", "),
          })}
        </p>
      ) : null}
      {data && data.rows.length ? (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm tabular-nums">
            <caption className="sr-only">{fm(afm.previewCaption)}</caption>
            <thead>
              <tr className="text-start text-xs text-fg-muted">
                <th scope="col" className="text-start font-normal">
                  {fm(afm.colYear)}
                </th>
                <th scope="col" className="text-end font-normal">
                  {fm(afm.colBook)}
                </th>
                <th scope="col" className="text-end font-normal">
                  {fm(afm.colNbv)}
                </th>
                <th scope="col" className="text-end font-normal">
                  {fm(afm.colCca)}
                </th>
                <th scope="col" className="text-end font-normal">
                  {fm(afm.colUcc)}
                </th>
              </tr>
            </thead>
            <tbody>
              {data.rows.map((row) => (
                <tr key={row.end} data-preview-row={row.end}>
                  <th scope="row" className="text-start font-normal">
                    {formatDate(row.end, { locale })}
                  </th>
                  <td className="text-end" data-book="">
                    {money(row.book_charge)}
                  </td>
                  <td className="text-end">{money(row.book_closing_nbv)}</td>
                  <td className="text-end" data-cca="">
                    {money(row.cca)}
                  </td>
                  <td className="text-end">{money(row.ucc_closing)}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="font-semibold">
                <th scope="row" className="text-start">
                  {fm(afm.previewTotal)}
                </th>
                <td className="text-end">{money(data.totals.book_charge)}</td>
                <td />
                <td className="text-end">{money(data.totals.cca)}</td>
                <td />
              </tr>
            </tfoot>
          </table>
        </div>
      ) : null}
    </section>
  );
}
