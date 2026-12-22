"use client";

/**
 * Compare price scenarios (H-12-T13, wireframe H-12.4),
 * `/o/:org/inventory/pricing/scenarios/compare?ids=a,b,c`: up to three scenarios beside the
 * baseline — units, revenue, COGS, variable costs, CM, Δ CM vs baseline (signed, with words), CM %
 * and the warnings —, the one with the highest Δ CM named in words, a note when the baselines
 * differ, and links to open or apply each one. Every figure is an estimate (the disclaimer).
 */
import { Badge, Button, ErrorState, formatMoney, formatNumber, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { useFormatMessage, type MessageDescriptor } from "@/i18n";

import {
  pricingApi,
  type Comparison,
  type Figures,
  type Refusal,
  type ScenarioSummary,
} from "./pricingApi";
import { pc, pe, pl, pm } from "./pricingMessages";
import { Delta } from "./ScenarioEditor";

export const MAX_COMPARE = 3;

function cmPct(figures: Figures | undefined): string | null {
  const revenue = Number(figures?.revenue ?? 0);
  if (!revenue) return null;
  return ((Number(figures?.cm ?? 0) / revenue) * 100).toFixed(1);
}

export function ScenarioCompare({ org, ids }: Readonly<{ org: string; ids: string[] }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const money = (value: string | undefined) => (value ? formatMoney(value, { locale }) : "");
  const [body, setBody] = useState<Comparison | null>(null);
  const [error, setError] = useState("");
  const key = ids.join(",");

  const enough = ids.length >= 2;

  const load = useCallback(async () => {
    if (key.split(",").filter(Boolean).length < 2) return;
    setError("");
    const result = await pricingApi.compare(org, key.split(",").filter(Boolean));
    if (result.status === 200) setBody(result.body as Comparison);
    else setError((result.body as Refusal | null)?.detail || fm(pc.loadError));
  }, [org, key, fm]);

  useEffect(() => {
    void load();
  }, [load]);

  if (!enough)
    return (
      <main className="p-6">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(pc.title)}</h1>
        <p className="mt-2 max-w-3xl text-sm text-fg-muted" role="status">
          {fm(pc.pickTwo)}
        </p>
        <Link
          href={`/o/${org}/inventory/pricing/scenarios`}
          className="mt-4 inline-block text-link"
        >
          {fm(pc.backToList)}
        </Link>
      </main>
    );
  if (error)
    return (
      <main className="p-6">
        <ErrorState
          title={fm(pc.loadError)}
          body={error}
          retryLabel={fm(pm.retry)}
          onRetry={() => void load()}
        />
      </main>
    );
  if (!body)
    return (
      <main className="p-6">
        <p role="status">{fm(pm.loading)}</p>
      </main>
    );
  const scenarios = body.scenarios;
  const first = scenarios[0];
  const differ = scenarios.some(
    (s) => s.baseline.from !== first?.baseline.from || s.baseline.to !== first?.baseline.to,
  );
  const base = first?.totals.baseline;
  const rows: [MessageDescriptor, (f: Figures | undefined) => string][] = [
    [pc.units, (f) => (f ? formatNumber(f.units, { locale }) : "")],
    [pc.revenue, (f) => money(f?.revenue)],
    [pc.cogs, (f) => money(f?.cogs)],
    [pc.variable, (f) => money(f?.variable_costs)],
    [pc.cm, (f) => money(f?.cm)],
  ];
  const head = (s: ScenarioSummary) => (
    <th key={s.id} scope="col" className="px-3 py-2 text-end" data-column={s.id}>
      <span className="block">{s.name}</span>
      {body.best === s.id ? (
        <Badge tone="success" data-best="">
          {fm(pc.best)}
        </Badge>
      ) : null}
    </th>
  );

  return (
    <main className="flex flex-col gap-4 p-6" data-scenario-compare="">
      <Link href={`/o/${org}/inventory/pricing/scenarios`} className="text-sm text-link">
        {fm(pl.title)}
      </Link>
      <header className="flex flex-wrap items-center gap-2">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(pc.title)}</h1>
        <Badge tone="warning">{fm(pe.estimate)}</Badge>
      </header>
      <p className="text-sm text-fg-muted">{fm(pc.lead)}</p>
      {differ ? (
        <p role="note" className="rounded-md bg-surface-muted p-2 text-sm">
          {fm(pc.baselinesDiffer)}
        </p>
      ) : null}
      <div className="overflow-x-auto rounded-md border border-border">
        <table className="w-full text-sm" data-testid="compare-table">
          <caption className="sr-only">{fm(pc.title)}</caption>
          <thead>
            <tr className="text-fg-muted">
              <th scope="col" className="px-3 py-2 text-start">
                {fm(pc.measure)}
              </th>
              <th scope="col" className="px-3 py-2 text-end">
                {fm(pc.baseline)}
              </th>
              {scenarios.map(head)}
            </tr>
          </thead>
          <tbody>
            {rows.map(([label, value]) => (
              <tr key={label.id} className="border-t border-border">
                <th scope="row" className="px-3 py-2 text-start font-normal">
                  {fm(label)}
                </th>
                <td className="px-3 py-2 text-end tabular-nums">{value(base)}</td>
                {scenarios.map((s) => (
                  <td key={s.id} className="px-3 py-2 text-end tabular-nums">
                    {value(s.totals.projected)}
                  </td>
                ))}
              </tr>
            ))}
            <tr className="border-t border-border" data-row="delta-cm">
              <th scope="row" className="px-3 py-2 text-start font-semibold">
                {fm(pc.deltaCm)}
              </th>
              <td className="px-3 py-2 text-end">{fm(pm.notDefined)}</td>
              {scenarios.map((s) => (
                <td key={s.id} className="px-3 py-2 text-end font-semibold">
                  <Delta value={s.totals.delta_cm ?? null} money />
                </td>
              ))}
            </tr>
            <tr className="border-t border-border">
              <th scope="row" className="px-3 py-2 text-start font-normal">
                {fm(pc.cmPct)}
              </th>
              <td className="px-3 py-2 text-end tabular-nums">
                {cmPct(base) ?? fm(pm.notDefined)}
              </td>
              {scenarios.map((s) => (
                <td key={s.id} className="px-3 py-2 text-end tabular-nums">
                  {cmPct(s.totals.projected) ?? fm(pm.notDefined)}
                </td>
              ))}
            </tr>
            <tr className="border-t border-border">
              <th scope="row" className="px-3 py-2 text-start font-normal">
                {fm(pc.checks)}
              </th>
              <td className="px-3 py-2 text-end">{fm(pm.notDefined)}</td>
              {scenarios.map((s) => (
                <td key={s.id} className="px-3 py-2 text-end">
                  {fm(pc.warnings, { count: s.totals.warnings ?? 0 })}
                </td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>
      <div className="flex flex-wrap gap-2">
        {scenarios.map((s) => (
          <span key={s.id} className="flex gap-2">
            <Button variant="secondary" asChild>
              <Link href={`/o/${org}/inventory/pricing/scenarios/${s.id}`}>
                {fm(pc.open, { name: s.name })}
              </Link>
            </Button>
            {s.status === "draft" ? (
              <Button asChild>
                <Link href={`/o/${org}/inventory/pricing/scenarios/${s.id}?apply=1`}>
                  {fm(pc.apply, { name: s.name })}
                </Link>
              </Button>
            ) : null}
          </span>
        ))}
      </div>
      <p className="text-sm font-semibold text-warning" data-testid="disclaimer">
        {body.disclaimer}
      </p>
    </main>
  );
}
