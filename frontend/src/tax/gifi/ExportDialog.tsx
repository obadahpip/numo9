"use client";

/**
 * T2 GIFI export dialog (G-07-T10), opened from the GIFI mapper.
 *
 * Before anything is downloaded the dialog shows the **tie-out summary** of the export it would
 * produce (`GET tax/gifi/export`): each row — total assets (2599), total liabilities (3499),
 * equity incl. the year's earnings (3620), net income (3680) — with the tax-book trial balance
 * figure, the export figure and the difference, and the verdict in words ("Tax-book TB = export"
 * or "The export doesn't match the tax book"); the balance-sheet check 2599 = 3640; net income
 * 9999; the tax-book trial balance totals; and the Schedule 141 answers (defaults from the
 * practice until saved). While accounts block the export (unmapped with a tax-book balance) they
 * are listed instead and the downloads are disabled; otherwise "Download CSV" and "Download GIFI
 * file (.gfi)" fetch the files (`tax/gifi/export/csv|gfi`). Changing the tax year end reloads.
 */
import { Badge, Button, Dialog, Input, Spinner } from "@numo9/ui";
import { useCallback, useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { exportFileUrl, gifiApi, type ExportPreview } from "./api";
import { useDay, useMoney } from "./GifiMapper";
import { gifiMessages as m } from "./messages";

function amountOf(preview: ExportPreview, code: string): string {
  const line = [...preview.schedules["100"], ...preview.schedules["125"]].find(
    (item) => item.code === code,
  );
  return line?.amount ?? "0.00";
}

export function TieOutSummary({ preview }: { preview: ExportPreview }) {
  const fm = useFormatMessage();
  const money = useMoney();
  const day = useDay();
  const ties = preview.checks.ties_to_tax_book;
  const balanced = preview.checks.balance_sheet_balances;
  const values = {
    amount: money(amountOf(preview, "2599")),
    total: money(amountOf(preview, "3640")),
  };
  return (
    <section
      aria-labelledby="gifi-tie-out-heading"
      className="flex flex-col gap-2"
      data-testid="gifi-tie-out"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 id="gifi-tie-out-heading" className="font-semibold">
          {fm(m.tieOutHeading)}
        </h3>
        <span data-testid="gifi-tie-out-verdict">
          <Badge tone={ties ? "success" : "danger"} dot>
            {fm(ties ? m.ties : m.doesNotTie)}
          </Badge>
        </span>
      </div>
      <div className="relative overflow-x-auto" data-table-scroll="">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-border-strong">
              <th scope="col" className="py-1 text-start">
                {fm(m.colLine)}
              </th>
              <th scope="col" className="py-1 text-end">
                {fm(m.colTaxBook)}
              </th>
              <th scope="col" className="py-1 text-end">
                {fm(m.colExport)}
              </th>
              <th scope="col" className="py-1 text-end">
                {fm(m.colDifference)}
              </th>
            </tr>
          </thead>
          <tbody>
            {preview.tie_out.map((row) => (
              <tr
                key={row.key}
                className="border-b border-border"
                data-testid={`gifi-tie-${row.key}`}
              >
                <th scope="row" className="py-1 text-start font-normal">
                  {row.label}
                </th>
                <td className="py-1 text-end tabular-nums">{money(row.tax_book)}</td>
                <td className="py-1 text-end tabular-nums">{money(row.export)}</td>
                <td
                  className={`py-1 text-end font-semibold tabular-nums ${row.difference === "0.00" ? "" : "text-fg-danger"}`}
                >
                  {money(row.difference)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p
        className={balanced ? "" : "font-semibold text-fg-danger"}
        data-testid="gifi-balance-check"
      >
        {fm(balanced ? m.balanceCheck : m.balanceFails, values)}
      </p>
      <p>{fm(m.netIncome, { amount: money(amountOf(preview, "9999")) })}</p>
      <p className="text-sm text-fg-muted">
        {fm(m.tbTotals, {
          date: day(preview.tax_trial_balance.as_of),
          debit: money(preview.tax_trial_balance.total_debit),
          credit: money(preview.tax_trial_balance.total_credit),
        })}
      </p>
    </section>
  );
}

export function ExportDialog({ org, yearEnd: initial }: { org: string; yearEnd: string }) {
  const fm = useFormatMessage();
  const money = useMoney();
  const [open, setOpen] = useState(false);
  const [yearEnd, setYearEnd] = useState(initial);
  const [preview, setPreview] = useState<ExportPreview | null>(null);
  const [failed, setFailed] = useState(false);

  const load = useCallback(async () => {
    setPreview(null);
    setFailed(false);
    const result = await gifiApi.preview(org, yearEnd || undefined);
    if (result.status !== 200) {
      setFailed(true);
      return;
    }
    setPreview(result.body);
  }, [org, yearEnd]);

  useEffect(() => {
    if (open) void load();
  }, [open, load]);

  const ready = preview?.ready ?? false;
  const download = (file: "csv" | "gfi", label: string) =>
    ready ? (
      <a
        className="n9-press inline-flex min-h-touch-target items-center rounded-[0.8125rem] bg-surface-accent px-4 font-semibold text-fg-on-accent hover:bg-surface-accent-hover"
        href={exportFileUrl(org, file, preview!.year.end)}
        download
      >
        {label}
      </a>
    ) : (
      <Button disabled>{label}</Button>
    );

  return (
    <Dialog
      open={open}
      onOpenChange={setOpen}
      trigger={<Button variant="secondary">{fm(m.openExport)}</Button>}
      title={fm(m.exportTitle)}
      description={fm(m.exportDescription)}
      closeLabel={fm(m.close)}
      size="lg"
      footer={
        <>
          {download("csv", fm(m.downloadCsv))}
          {download("gfi", fm(m.downloadGfi))}
        </>
      }
    >
      <div className="flex flex-col gap-4">
        <label className="flex max-w-xs flex-col text-sm">
          {fm(m.yearEnd)}
          <Input type="date" value={yearEnd} onChange={(event) => setYearEnd(event.target.value)} />
        </label>
        {failed ? <p role="alert">{fm(m.previewFailed)}</p> : null}
        {!preview && !failed ? (
          <p className="flex items-center gap-2" role="status">
            <Spinner /> {fm(m.loading)}
          </p>
        ) : null}
        {preview && preview.blockers.length > 0 ? (
          <section
            aria-labelledby="gifi-blockers-heading"
            className="flex flex-col gap-1"
            data-testid="gifi-blockers"
          >
            <h3 id="gifi-blockers-heading" className="font-semibold text-fg-danger">
              {fm(m.blockersHeading)}
            </h3>
            <ul className="list-disc ps-5 text-sm">
              {preview.blockers.map((item) => (
                <li key={item.account}>
                  {fm(m.blockerLine, {
                    code: item.code,
                    name: item.name,
                    amount: money(item.amount),
                  })}
                </li>
              ))}
            </ul>
          </section>
        ) : null}
        {preview ? <TieOutSummary preview={preview} /> : null}
        {preview ? (
          <section aria-labelledby="gifi-141-heading" className="flex flex-col gap-1">
            <h3 id="gifi-141-heading" className="font-semibold">
              {fm(m.schedule141Heading)}
            </h3>
            {!preview.schedule_141.saved && preview.schedule_141.practice ? (
              <p className="text-sm text-fg-muted">
                {fm(m.schedule141Defaults, { practice: preview.schedule_141.practice })}
              </p>
            ) : null}
            <dl className="grid grid-cols-[2fr_1fr] gap-x-4 text-sm">
              {preview.schedule_141.rows.map((row) => (
                <div key={row.key} className="contents">
                  <dt>{row.question}</dt>
                  <dd className="font-semibold">{row.answer}</dd>
                </div>
              ))}
            </dl>
          </section>
        ) : null}
      </div>
    </Dialog>
  );
}
