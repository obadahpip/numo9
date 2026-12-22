"use client";

/**
 * Price scenarios (H-12-T12), `/o/:org/inventory/pricing/scenarios`: every scenario with its
 * status, baseline period, number of items, Δ contribution margin (an estimate) and warnings; each
 * opens its editor. H-12-T13 adds the selection of up to three scenarios to compare.
 */
import { Badge, Button, EmptyState, ErrorState, formatMoney, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useState, type ReactNode } from "react";

import { useFormatMessage } from "@/i18n";

import { pricingApi, signed, type ScenarioSummary } from "./pricingApi";
import { pe, pl, pm } from "./pricingMessages";
import { Delta, STATUS } from "./ScenarioEditor";

export function ScenarioList({
  org,
  selection,
}: Readonly<{
  org: string;
  /** A selection column and its actions (H-12-T13). */
  selection?: {
    header: ReactNode;
    cell: (scenario: ScenarioSummary) => ReactNode;
    bar: ReactNode;
  };
}>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [rows, setRows] = useState<ScenarioSummary[] | null>(null);
  const [failed, setFailed] = useState(false);

  const load = useCallback(async () => {
    setFailed(false);
    const result = await pricingApi.scenarios(org);
    if (result.status === 200) setRows(result.body.results);
    else setFailed(true);
  }, [org]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <main className="flex flex-col gap-4 p-6" data-scenario-list="">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(pl.title)}</h1>
          <p className="max-w-3xl text-sm text-fg-muted">{fm(pl.lead)}</p>
        </div>
        <Button variant="secondary" asChild>
          <Link href={`/o/${org}/inventory/analytics/margins`}>{fm(pl.margins)}</Link>
        </Button>
      </header>
      {selection?.bar}
      {failed ? (
        <ErrorState
          title={fm(pl.loadError)}
          retryLabel={fm(pm.retry)}
          onRetry={() => void load()}
        />
      ) : rows === null ? (
        <p role="status">{fm(pm.loading)}</p>
      ) : !rows.length ? (
        <EmptyState title={fm(pl.emptyTitle)} body={fm(pl.emptyBody)} />
      ) : (
        <div className="overflow-x-auto rounded-md border border-border">
          <table className="w-full text-sm" data-testid="scenario-list">
            <caption className="sr-only">{fm(pl.title)}</caption>
            <thead>
              <tr className="text-fg-muted">
                {selection ? (
                  <th scope="col" className="px-2 py-2">
                    {selection.header}
                  </th>
                ) : null}
                {[pl.colName, pl.colStatus, pl.colBaseline].map((h) => (
                  <th key={h.id} scope="col" className="px-3 py-2 text-start">
                    {fm(h)}
                  </th>
                ))}
                {[pl.colLines, pl.colDeltaCm, pl.colWarnings].map((h) => (
                  <th key={h.id} scope="col" className="px-3 py-2 text-end">
                    {fm(h)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => {
                const [label, tone] = STATUS[row.status];
                const delta = row.totals.delta_cm ?? null;
                return (
                  <tr key={row.id} className="border-t border-border" data-scenario={row.id}>
                    {selection ? <td className="px-2 py-2">{selection.cell(row)}</td> : null}
                    <th scope="row" className="px-3 py-2 text-start font-medium">
                      <Link
                        href={`/o/${org}/inventory/pricing/scenarios/${row.id}`}
                        className="text-link"
                      >
                        {row.name}
                      </Link>
                    </th>
                    <td className="flex gap-1 px-3 py-2">
                      <Badge tone={tone}>{fm(label)}</Badge>
                      {row.estimate && row.status === "draft" ? (
                        <Badge tone="warning">{fm(pe.estimate)}</Badge>
                      ) : null}
                    </td>
                    <td className="px-3 py-2">
                      {fm(pm.periodRange, { from: row.baseline.from, to: row.baseline.to })}
                    </td>
                    <td className="px-3 py-2 text-end tabular-nums">{row.totals.lines ?? 0}</td>
                    <td className="px-3 py-2 text-end" title={delta ? signed(delta) : undefined}>
                      {delta ? <Delta value={delta} money /> : formatMoney("0", { locale })}
                    </td>
                    <td className="px-3 py-2 text-end tabular-nums">{row.totals.warnings ?? 0}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </main>
  );
}
