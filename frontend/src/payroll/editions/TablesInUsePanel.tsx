"use client";

/**
 * "Tables in use" panel of payroll settings (N-12-T15), next to "Constants in use" (N-01-T07):
 * for a pay date (default today), the CRA edition each jurisdiction's payroll uses — federal and
 * the 13 provinces and territories (Quebec provincial tax from Revenu Québec's tables in the same
 * edition) — with its effective dates, then the editions in force over time, the one in use marked
 * and a later one announced ("Applies from July 1, 2026"). Read-only: editions are uploaded and
 * activated by the Platform Owner in the console. Data: `GET /payroll/editions` (N-12-T13).
 */
import { Badge } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { tablesInUseApi, type EditionInForce, type TablesInUse } from "./editionsApi";
import { tm } from "./messages";

const FIELD = "min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg";

function today(): string {
  const now = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

function dayBefore(value: string): string {
  const day = new Date(`${value}T00:00:00Z`);
  day.setUTCDate(day.getUTCDate() - 1);
  return day.toISOString().slice(0, 10);
}

interface Props {
  org: string;
  /** Pay date `YYYY-MM-DD`; default today. */
  date?: string;
}

export function TablesInUsePanel({ org, date: initial }: Readonly<Props>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const ids = useId();
  const [date, setDate] = useState(initial ?? today());
  const [data, setData] = useState<TablesInUse | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let live = true;
    setFailed(false);
    void tablesInUseApi.get(org, date).then((r) => {
      if (!live) return;
      if (r.status !== 200) {
        setData(null);
        setFailed(true);
        return;
      }
      setData(r.body);
    });
    return () => {
      live = false;
    };
  }, [org, date]);

  const day = (value: string) =>
    new Intl.DateTimeFormat(locale, { dateStyle: "long", timeZone: "UTC" }).format(
      new Date(`${value}T00:00:00Z`),
    );
  const until = (edition: EditionInForce) =>
    edition.effective_until ? day(dayBefore(edition.effective_until)) : fm(tm.ongoing);
  const anyInUse = data?.in_use.some((row) => row.edition !== null) ?? false;

  return (
    <section
      id="tables-in-use"
      data-payroll-tables-in-use
      aria-labelledby={`${ids}-title`}
      className="flex flex-col gap-4 rounded-lg border border-border bg-surface p-4"
    >
      <h2 id={`${ids}-title`} className="text-lg font-semibold text-fg">
        {fm(tm.title)}
      </h2>
      <p className="text-sm text-fg-muted">{fm(tm.intro)}</p>
      <label className="flex w-fit flex-col gap-1 text-sm text-fg" htmlFor={`${ids}-date`}>
        {fm(tm.date)}
        <input
          id={`${ids}-date`}
          type="date"
          className={FIELD}
          value={date}
          onChange={(e) => e.target.value && setDate(e.target.value)}
        />
      </label>
      {failed && (
        <p role="alert" className="text-sm text-fg-danger">
          {fm(tm.unavailable)}
        </p>
      )}
      {!failed && !data && (
        <p role="status" className="text-sm text-fg-muted">
          {fm(tm.loading)}
        </p>
      )}
      {data && !anyInUse && (
        <p role="alert" className="text-sm font-medium text-fg-warning" data-no-tables>
          {fm(tm.none, { date: day(data.date) })}
        </p>
      )}
      {data && anyInUse && (
        <div className="overflow-x-auto rounded-md border border-border">
          <table className="w-full text-sm">
            <thead className="bg-surface-muted text-fg-muted">
              <tr>
                <th scope="col" className="px-3 py-2 text-start font-semibold">
                  {fm(tm.colJurisdiction)}
                </th>
                <th scope="col" className="px-3 py-2 text-start font-semibold">
                  {fm(tm.colEdition)}
                </th>
                <th scope="col" className="px-3 py-2 text-start font-semibold">
                  {fm(tm.colFrom)}
                </th>
                <th scope="col" className="px-3 py-2 text-start font-semibold">
                  {fm(tm.colUntil)}
                </th>
              </tr>
            </thead>
            <tbody>
              {data.in_use.map(({ jurisdiction, jurisdiction_label, edition }) =>
                edition ? (
                  <tr
                    key={jurisdiction}
                    className="border-t border-border"
                    data-jurisdiction={jurisdiction}
                  >
                    <th scope="row" className="px-3 py-2 text-start font-medium text-fg">
                      {jurisdiction_label}
                    </th>
                    <td className="px-3 py-2 text-fg">{edition.name}</td>
                    <td className="px-3 py-2 text-fg">{day(edition.effective_from)}</td>
                    <td className="px-3 py-2 text-fg-muted">{until(edition)}</td>
                  </tr>
                ) : null,
              )}
            </tbody>
          </table>
        </div>
      )}
      {data && data.editions.length > 0 && (
        <div className="flex flex-col gap-2">
          <h3 className="text-sm font-semibold text-fg">{fm(tm.historyTitle)}</h3>
          <ul className="flex flex-col gap-1 text-sm">
            {data.editions.map((edition) => (
              <li
                key={edition.id}
                className="flex flex-wrap items-center gap-2"
                data-edition-history={edition.id}
              >
                <span className="font-medium text-fg">{edition.name}</span>
                <span className="text-fg-muted">
                  {edition.effective_until
                    ? fm(tm.period, {
                        from: day(edition.effective_from),
                        until: day(dayBefore(edition.effective_until)),
                      })
                    : fm(tm.from, { from: day(edition.effective_from) })}
                </span>
                {edition.in_use && (
                  <Badge tone="success" dot>
                    {fm(tm.inUse, { date: day(data.date) })}
                  </Badge>
                )}
                {!edition.in_use && edition.effective_from > data.date && (
                  <Badge tone="info">
                    {fm(tm.upcoming, { date: day(edition.effective_from) })}
                  </Badge>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
