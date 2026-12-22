"use client";

/**
 * The stub viewer (N-05-T09, frame n05-501): the issued figures of one stub version, readable on
 * a phone — take-home pay first with the masked account, then each section collapsed to its
 * total and year to date (a `<details>` per section, open on wide screens is the reader's
 * choice), the vacation balance, **Download PDF** (a 5-minute signed link), links to the run line
 * and the payroll journal, and the version history (current / kept). The figures are those the
 * stub was issued with (`data`), never recalculated here.
 */
import { Button } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useId, useState, type ReactNode } from "react";

import { useFormatMessage } from "@/i18n";

import { formatDay, formatMoney, formatPeriod } from "../runs/format";
import { sm } from "./messages";
import { journalHref, runLineHref, stubApi, type StubDetail } from "./stubApi";

const SPACE = " ";
const SEP = " \u00B7 ";

interface Props {
  org: string;
  stub: StubDetail;
  /** Extra actions (the re-issue button, N-05-T10). */
  actions?: ReactNode;
}

export function StubViewer({ org, stub, actions }: Readonly<Props>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const id = useId();
  const [error, setError] = useState("");
  const data = stub.data;
  const money = (value: string) => formatMoney(locale, value);

  const download = async () => {
    setError("");
    const answer = await stubApi.pdf(org, stub.id);
    if (answer.status === 200 && answer.body?.url) {
      window.location.assign(answer.body.url);
      return;
    }
    setError(fm(sm.downloadFailed));
  };

  return (
    <section aria-labelledby={`${id}-title`} className="flex flex-col gap-4" data-stub-viewer>
      <header className="flex flex-col gap-1">
        <h2 id={`${id}-title`} className="text-lg font-semibold text-fg">
          {fm(sm.viewerTitle, { name: stub.worker.name, number: stub.run.number })}
          {SPACE}
          <span className="rounded-full border border-border px-2 py-0.5 text-xs font-bold">
            {fm(sm.version, { version: stub.version })}
          </span>
        </h2>
        <p className="text-sm text-fg-muted">
          {fm(sm.period, {
            period: formatPeriod(locale, data.run.period_start, data.run.period_end),
            payDate: formatDay(locale, data.run.pay_date),
          })}
          {SEP + data.employer.name}
        </p>
      </header>
      <div className="rounded-lg border-2 border-accent bg-surface-raised p-4">
        <p className="text-sm font-semibold text-fg">{fm(sm.takeHome)}</p>
        <p className="text-3xl font-extrabold text-fg" data-net>
          {money(data.totals.net)}
        </p>
        <p className="text-sm text-fg-muted">
          {data.deposit.method === "cheque"
            ? fm(sm.netPayCheque)
            : fm(sm.netPayDeposit, { account: data.deposit.account || "—" })}
        </p>
      </div>
      <div className="flex flex-col gap-2">
        {data.sections.map((section) => (
          <details
            key={section.key}
            className="rounded-lg border border-border bg-surface p-3"
            data-section={section.key}
          >
            <summary className="flex min-h-11 cursor-pointer flex-wrap items-center justify-between gap-2">
              <span className="font-semibold text-fg">{section.title}</span>
              <span className="text-right">
                <span className="font-bold text-fg">{money(section.current)}</span>
                {SPACE}
                <span className="text-xs text-fg-muted">
                  {fm(sm.ytd, { amount: money(section.ytd) })}
                </span>
              </span>
            </summary>
            <div className="relative overflow-x-auto" data-table-scroll="">
              <table className="mt-2 w-full text-sm">
                <thead>
                  <tr className="text-left text-xs text-fg-muted">
                    <th scope="col">{fm(sm.colItem)}</th>
                    <th scope="col" className="text-right">
                      {fm(sm.colCurrent)}
                    </th>
                    <th scope="col" className="text-right">
                      {fm(sm.colYtd)}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {section.rows.map((row) => (
                    <tr key={row.key} className="border-t border-border">
                      <th scope="row" className="py-1 text-left font-normal">
                        {row.label}
                      </th>
                      <td className="py-1 text-right tabular-nums">{money(row.current)}</td>
                      <td className="py-1 text-right tabular-nums">{money(row.ytd)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        ))}
      </div>
      {data.vacation && (
        <div className="rounded-lg border border-border bg-surface p-3">
          <p className="font-semibold text-fg">{fm(sm.vacation)}</p>
          <p className="text-sm text-fg-muted">
            {fm(sm.vacationBalance, { days: data.vacation.days, hours: data.vacation.hours })}
            {data.vacation.amount !== null &&
              SEP + fm(sm.vacationBanked, { amount: money(data.vacation.amount) })}
          </p>
        </div>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <Button variant="primary" onClick={download} className="min-h-11">
          {fm(sm.download)}
        </Button>
        {actions}
        <Link
          href={runLineHref(org, stub.run.id, stub.worker.id)}
          className="font-semibold text-fg-link underline"
        >
          {fm(sm.openLine)}
        </Link>
        {stub.run.journal && (
          <Link
            href={journalHref(org, stub.run.journal.id)}
            className="font-semibold text-fg-link underline"
          >
            {fm(sm.openJournal, { number: String(stub.run.journal.number) })}
          </Link>
        )}
      </div>
      {error && (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      )}
      <div>
        <h3 className="text-sm font-semibold text-fg">{fm(sm.versions)}</h3>
        <ol className="mt-1 flex flex-col gap-1 text-sm">
          {stub.history.map((version) => (
            <li key={version.id} className="flex flex-wrap items-center gap-2" data-version>
              <span className="rounded-full border border-border px-2 py-0.5 text-xs font-bold">
                {fm(sm.version, { version: version.version })}
              </span>
              <span>
                {fm(sm.versionLine, {
                  date: formatDay(locale, version.created_at),
                  name: version.created_by ?? fm(sm.system),
                })}
              </span>
              <span className="text-fg-muted">{version.reason || fm(sm.original)}</span>
              <span className="text-fg-muted">
                {version.is_current ? fm(sm.current) : fm(sm.kept)}
              </span>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}
