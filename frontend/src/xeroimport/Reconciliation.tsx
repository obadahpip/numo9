"use client";

/**
 * Reconciliation (T-01-T46, wireframe 706 — Flow B): the hero difference with Xero, a month strip
 * (the opening at the conversion date, then every month-end with a trial balance), the comparison
 * table sorted by code (Xero opening / movement / closing, Numo9, difference), a drill-down drawer
 * per account (Xero's trial balance rows with their file and row, Numo9's lines of the period)
 * with "Explain this difference", the ranking of the largest differences and the receivables /
 * payables per contact. The CSV export is exactly the table on screen.
 */
import { Button, Drawer, Spinner } from "@numo9/ui";
import { useEffect, useMemo, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { xeroImportApi, type Batch, type Tieout, type TieoutDrill, type TieoutRow } from "./api";
import { tm } from "./tieoutMessages";

const ZERO = "0.00";

function cents(value: string): number {
  return Math.round(Number(value) * 100);
}

function money(value: number): string {
  return (value / 100).toFixed(2);
}

export interface ComparisonRow extends TieoutRow {
  opening: string;
  movement: string;
}

/** The table of one date: rows sorted by code, Xero's opening from the previous date. */
export function comparison(tieout: Tieout, index: number): ComparisonRow[] {
  const date = tieout.dates[index];
  if (!date) return [];
  const previous = index > 0 ? tieout.dates[index - 1] : undefined;
  const before = new Map(previous?.rows.map((r) => [r.xero_code || r.numo9_codes.join(","), r]));
  return [...date.rows]
    .sort((a, b) =>
      (a.xero_code || a.numo9_codes[0] || "").localeCompare(b.xero_code || b.numo9_codes[0] || ""),
    )
    .map((row) => {
      const opening = before.get(row.xero_code || row.numo9_codes.join(","))?.xero ?? ZERO;
      return { ...row, opening, movement: money(cents(row.xero) - cents(opening)) };
    });
}

export function comparisonCsv(rows: ComparisonRow[]): string {
  const quote = (text: string) => `"${text.replace(/"/g, '""')}"`;
  const lines = [
    ["code", "account", "xero_opening", "xero_movement", "xero_closing", "numo9", "difference"],
  ];
  for (const r of rows) {
    lines.push([
      r.xero_code || r.numo9_codes.join(" "),
      r.name,
      r.opening,
      r.movement,
      r.xero,
      r.numo9,
      r.difference,
    ]);
  }
  return lines.map((l) => l.map(quote).join(",")).join("\n");
}

export interface ReconciliationProps {
  org: string;
  batch: Batch;
}

export function Reconciliation({ org, batch }: ReconciliationProps) {
  const fm = useFormatMessage();
  const [tieout, setTieout] = useState<Tieout | null>(null);
  const [index, setIndex] = useState(0);
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState<ComparisonRow | null>(null);
  const [drill, setDrill] = useState<TieoutDrill | null>(null);
  const [explained, setExplained] = useState(false);

  useEffect(() => {
    void xeroImportApi
      .tieoutReport(org, batch.id)
      .then((answer) => answer.status === 200 && setTieout(answer.body))
      .catch(() => null);
  }, [org, batch.id]);

  const run = async () => {
    setBusy(true);
    const answer = await xeroImportApi.tieout(org, batch.id).catch(() => null);
    setBusy(false);
    if (answer?.status === 200) setTieout(answer.body);
  };

  const rows = useMemo(() => (tieout ? comparison(tieout, index) : []), [tieout, index]);
  const date = tieout?.dates[index];

  const openRow = async (row: ComparisonRow) => {
    setOpen(row);
    setDrill(null);
    setExplained(false);
    if (!date) return;
    const code = row.xero_code || row.numo9_codes[0] || "";
    const answer = await xeroImportApi
      .tieoutDrill(org, batch.id, code, date.date)
      .catch(() => null);
    if (answer?.status === 200) setDrill(answer.body);
  };

  const differences = tieout?.ranking.length ?? 0;

  return (
    <section className="grid gap-4" aria-labelledby="tieout-hero">
      <div className="flex items-center gap-3">
        <Button onClick={() => void run()} loading={busy}>
          {fm(tieout ? tm.compareAgain : tm.compare)}
        </Button>
        {busy ? <Spinner /> : null}
      </div>
      {tieout ? (
        <>
          <div className="rounded border border-border p-4">
            <p id="tieout-hero" className="text-sm text-muted">
              {fm(tm.hero)}
            </p>
            <p className="text-3xl font-semibold" data-testid="tieout-difference">
              {tieout.difference}
            </p>
            <p role="status">
              {tieout.difference === ZERO ? fm(tm.tiesOut) : fm(tm.notYet, { count: differences })}
            </p>
          </div>
          <div className="flex flex-wrap gap-2" role="group" aria-label={fm(tm.months)}>
            {tieout.dates.map((d, i) => (
              <Button
                key={d.date}
                size="sm"
                variant={i === index ? "primary" : "secondary"}
                aria-pressed={i === index}
                onClick={() => setIndex(i)}
              >
                {fm(d.kind === "conversion" ? tm.conversionDate : tm.monthEnd, { date: d.date })}
                {d.difference !== ZERO
                  ? fm(tm.monthDifference, { difference: d.difference })
                  : null}
              </Button>
            ))}
          </div>
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-sm">
              <thead>
                <tr>
                  <th scope="col">{fm(tm.colCode)}</th>
                  <th scope="col">{fm(tm.colAccount)}</th>
                  <th scope="col">{fm(tm.colOpening)}</th>
                  <th scope="col">{fm(tm.colMovement)}</th>
                  <th scope="col">{fm(tm.colClosing)}</th>
                  <th scope="col">{fm(tm.colNumo9)}</th>
                  <th scope="col">{fm(tm.colDifference)}</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr
                    key={row.xero_code || row.numo9_codes.join(",")}
                    data-difference={row.difference !== ZERO ? "yes" : undefined}
                  >
                    <td>{row.xero_code || fm(tm.numo9Only)}</td>
                    <td>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => void openRow(row)}
                        aria-label={fm(tm.details, { account: row.name })}
                      >
                        {row.name}
                      </Button>
                    </td>
                    <td>{row.opening}</td>
                    <td>{row.movement}</td>
                    <td>{row.xero}</td>
                    <td>{row.numo9}</td>
                    <td>{row.difference}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <a
            className="text-sm underline"
            download={`tieout-${date?.date ?? ""}.csv`}
            href={`data:text/csv;charset=utf-8,${encodeURIComponent(comparisonCsv(rows))}`}
          >
            {fm(tm.exportCsv)}
          </a>
          {tieout.ranking.length ? (
            <section aria-label={fm(tm.ranking)}>
              <h3 className="font-semibold">{fm(tm.ranking)}</h3>
              <ol className="list-decimal ps-5">
                {tieout.ranking.map((item) => (
                  <li key={`${item.kind}:${item.key}`}>
                    {fm(tm.rankedItem, {
                      name: item.name || item.key,
                      difference: item.difference,
                      date: item.first_date,
                    })}
                  </li>
                ))}
              </ol>
            </section>
          ) : null}
          {tieout.subledgers.length ? (
            <details>
              <summary>{fm(tm.contacts)}</summary>
              <ul>
                {tieout.subledgers.map((row) => (
                  <li key={`${row.date}:${row.side}:${row.contact}`}>{fm(tm.contactRow, row)}</li>
                ))}
              </ul>
            </details>
          ) : null}
        </>
      ) : null}
      <Drawer
        open={open !== null}
        onOpenChange={(next) => !next && setOpen(null)}
        title={fm(tm.drawerTitle, { account: open?.name ?? "", date: date?.date ?? "" })}
        closeLabel={fm(tm.close)}
        size="lg"
        footer={
          <Button variant="secondary" onClick={() => setExplained(true)} disabled={!drill}>
            {fm(tm.explain)}
          </Button>
        }
      >
        {drill ? (
          <div className="grid gap-3">
            {explained ? <p role="status">{drill.explanation}</p> : null}
            <h4 className="font-semibold">{fm(tm.xeroRows)}</h4>
            <ul>
              {drill.xero_rows.length ? (
                drill.xero_rows.map((r) => (
                  <li key={`${r.file}:${r.row}`}>{fm(tm.sourceRow, r)}</li>
                ))
              ) : (
                <li>{fm(tm.noLines)}</li>
              )}
            </ul>
            <h4 className="font-semibold">{fm(tm.numo9Lines)}</h4>
            <ul>
              {drill.numo9_lines.length ? (
                drill.numo9_lines.map((l, i) => (
                  <li key={`${l.entry}:${i}`}>
                    {fm(tm.numo9Line, {
                      date: l.date,
                      journal: String(l.journal ?? ""),
                      narration: l.narration,
                      debit: l.debit,
                      credit: l.credit,
                    })}
                  </li>
                ))
              ) : (
                <li>{fm(tm.noLines)}</li>
              )}
            </ul>
          </div>
        ) : (
          <Spinner />
        )}
      </Drawer>
    </section>
  );
}
