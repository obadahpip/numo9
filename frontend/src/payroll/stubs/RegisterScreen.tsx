"use client";

/**
 * Payroll register (N-05-T09, frame n05-502), `/o/:org/payroll/register?run=2026-25` (or
 * `date_from` / `date_to`): the K-01 `payroll_register` report — employees as rows grouped by
 * department with subtotals, pay items as columns, the grand total — with the tie-out of each run
 * ("Ties to journal …" or the red "Fix before continuing" with the accounts that differ), exports
 * (PDF / XLSX / CSV) and a **drill-down**: an employee row opens their pay-run lines with links to
 * the run line, the stubs and the payroll journal.
 */
import { Button } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { formatDay, formatMoney } from "../runs/format";
import { gm } from "./messages";
import {
  journalHref,
  registerUrl,
  runLineHref,
  stubApi,
  stubsHref,
  type RegisterBody,
  type RegisterParams,
  type RegisterRow,
} from "./stubApi";

const FORMATS = ["pdf", "xlsx", "csv"] as const;
const ICON_OK = "\u2713\u00A0";
const ICON_CHECK = "\u26A0\u00A0";

interface Props {
  org: string;
  initial: RegisterParams;
}

export function RegisterScreen({ org, initial }: Readonly<Props>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const id = useId();
  const [form, setForm] = useState<RegisterParams>({ group_by: "department", ...initial });
  const [params, setParams] = useState<RegisterParams>({ group_by: "department", ...initial });
  const [body, setBody] = useState<RegisterBody | null>(null);
  const [error, setError] = useState("");
  const [drill, setDrill] = useState<RegisterRow | null>(null);
  const chosen = Boolean(params.run || (params.date_from && params.date_to));

  const load = useCallback(async () => {
    if (!chosen) return;
    setError("");
    const answer = await stubApi.register(org, params);
    if (answer.status === 200) setBody(answer.body);
    else {
      setBody(null);
      const detail = (answer.body as { detail?: string } | null)?.detail;
      setError(fm(gm.unavailable, { reason: detail ?? String(answer.status) }));
    }
  }, [org, params, chosen, fm]);

  useEffect(() => {
    void load();
  }, [load]);

  const value = (text: string | null, key: string) =>
    text === null ? "" : key === "hours" ? text : formatMoney(locale, text);

  const field = (name: keyof RegisterParams, label: string, type = "text") => (
    <label className="flex flex-col gap-1 text-sm">
      <span className="font-semibold text-fg">{label}</span>
      <input
        type={type}
        value={(form[name] as string | undefined) ?? ""}
        onChange={(event) => setForm({ ...form, [name]: event.target.value })}
        className="min-h-11 rounded-md border border-border bg-surface px-3"
      />
    </label>
  );

  return (
    <div className="flex flex-col gap-4">
      <h1 id={`${id}-title`} className="text-2xl font-semibold tracking-tight text-fg">
        {fm(gm.title)}
      </h1>
      <form
        className="flex flex-wrap items-end gap-3 rounded-lg border border-border bg-surface p-3"
        onSubmit={(event) => {
          event.preventDefault();
          setParams({ ...form });
        }}
      >
        {field("run", fm(gm.runLabel))}
        {field("date_from", fm(gm.fromLabel), "date")}
        {field("date_to", fm(gm.toLabel), "date")}
        {field("department", fm(gm.departmentLabel))}
        <label className="flex min-h-11 items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={form.group_by !== "none"}
            onChange={(event) =>
              setForm({ ...form, group_by: event.target.checked ? "department" : "none" })
            }
          />
          {fm(gm.groupLabel)}
        </label>
        <Button type="submit" variant="primary">
          {fm(gm.show)}
        </Button>
        {chosen && (
          <span className="flex gap-3 text-sm">
            {FORMATS.map((format) => (
              <a
                key={format}
                href={registerUrl(org, params, format)}
                className="font-semibold text-fg-link underline"
              >
                {fm(gm.export, { format: format.toUpperCase() })}
              </a>
            ))}
          </span>
        )}
      </form>
      {!chosen && <p className="text-sm text-fg-muted">{fm(gm.needParams)}</p>}
      {error && (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      )}
      {body && (
        <>
          <ul className="flex flex-wrap gap-2" aria-label={fm(gm.tieTitle)}>
            {body.runs.map((run) => {
              const journal = String(run.journal?.number ?? "");
              const ok = run.tieout?.status === "ok";
              const bad = run.tieout?.status === "failed";
              return (
                <li
                  key={run.id}
                  data-tieout={run.tieout?.status ?? "none"}
                  className={`rounded-full border px-3 py-1 text-xs font-bold ${
                    bad ? "border-fg-danger text-fg-danger" : "border-border text-fg"
                  }`}
                >
                  <span aria-hidden="true">{ok ? ICON_OK : bad ? ICON_CHECK : ""}</span>
                  {ok
                    ? fm(gm.ties, { journal })
                    : bad
                      ? fm(gm.doesNotTie, { run: run.number, journal })
                      : fm(gm.notChecked, { run: run.number })}
                </li>
              );
            })}
          </ul>
          {body.alerts.map((alert) => (
            <p key={alert.message} role="alert" className="text-sm text-fg-danger">
              {alert.message}
            </p>
          ))}
          <div className="overflow-x-auto">
            <table className="w-full text-sm" aria-labelledby={`${id}-title`}>
              <thead>
                <tr className="text-left text-xs text-fg-muted">
                  <th scope="col">{fm(gm.colEmployee)}</th>
                  {body.columns.map((column) => (
                    <th key={column.key} scope="col" className="text-right">
                      {column.label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {[...body.rows, ...body.totals].map((row) =>
                  row.kind === "section" ? (
                    <tr key={row.key} className="border-t border-border">
                      <th
                        scope="colgroup"
                        colSpan={body.columns.length + 1}
                        className="py-2 text-left"
                      >
                        {row.label}
                      </th>
                    </tr>
                  ) : (
                    <tr
                      key={row.key}
                      className={`border-t border-border ${row.kind === "total" ? "font-bold" : ""}`}
                      data-row={row.key}
                    >
                      <th scope="row" className="py-2 text-left font-normal">
                        {row.drill ? (
                          <button
                            type="button"
                            className="min-h-11 text-left text-fg-link underline"
                            aria-label={fm(gm.drill, { name: row.label })}
                            onClick={() => setDrill(row)}
                          >
                            {row.label}
                          </button>
                        ) : (
                          <span className={row.kind === "total" ? "font-bold" : ""}>
                            {row.label}
                          </span>
                        )}
                      </th>
                      {row.values.map((cell, index) => (
                        <td
                          key={body.columns[index]?.key ?? index}
                          className="py-2 text-right tabular-nums"
                        >
                          {value(cell, body.columns[index]?.key ?? "")}
                        </td>
                      ))}
                    </tr>
                  ),
                )}
              </tbody>
            </table>
          </div>
          {body.runs.some((run) => run.tieout) && (
            <section aria-labelledby={`${id}-tie`} className="flex flex-col gap-2">
              <h2 id={`${id}-tie`} className="text-lg font-semibold text-fg">
                {fm(gm.tieTitle)}
              </h2>
              {body.runs.map((run) =>
                run.tieout ? (
                  <table key={run.id} className="w-full max-w-3xl text-sm" data-tie-table>
                    <caption className="text-left text-fg-muted">{run.number}</caption>
                    <thead>
                      <tr className="text-left text-xs text-fg-muted">
                        <th scope="col">{fm(gm.colAccount)}</th>
                        <th scope="col" className="text-right">
                          {fm(gm.colRegister)}
                        </th>
                        <th scope="col" className="text-right">
                          {fm(gm.colJournal)}
                        </th>
                        <th scope="col" className="text-right">
                          {fm(gm.colDifference)}
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {run.tieout.rows.map((row) => (
                        <tr key={row.account} className="border-t border-border">
                          <th scope="row" className="py-1 text-left font-normal">
                            {row.name || row.code}
                          </th>
                          <td className="py-1 text-right tabular-nums">
                            {formatMoney(locale, row.register)}
                          </td>
                          <td className="py-1 text-right tabular-nums">
                            {formatMoney(locale, row.journal)}
                          </td>
                          <td
                            className={`py-1 text-right font-bold tabular-nums ${
                              Number(row.difference) ? "text-fg-danger" : "text-fg-success"
                            }`}
                          >
                            {formatMoney(locale, row.difference)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : null,
              )}
            </section>
          )}
        </>
      )}
      {drill?.drill && (
        <section
          aria-labelledby={`${id}-drill`}
          className="flex flex-col gap-2 rounded-lg border-2 border-border bg-surface-raised p-4"
          data-drill
        >
          <div className="flex items-center justify-between">
            <h2 id={`${id}-drill`} className="text-lg font-semibold text-fg">
              {fm(gm.drillTitle, { name: drill.label })}
            </h2>
            <Button onClick={() => setDrill(null)}>{fm(gm.close)}</Button>
          </div>
          <ul className="flex flex-col gap-2 text-sm">
            {drill.drill.lines.map((line) => (
              <li key={line.line} className="flex flex-wrap items-center gap-3">
                <span>
                  {fm(gm.drillLine, {
                    number: line.run_number,
                    payDate: formatDay(locale, line.pay_date),
                  })}
                </span>
                <Link
                  href={runLineHref(org, line.run, drill.drill?.worker ?? "")}
                  className="font-semibold text-fg-link underline"
                >
                  {fm(gm.openLine)}
                </Link>
                <Link
                  href={stubsHref(org, line.run)}
                  className="font-semibold text-fg-link underline"
                >
                  {fm(gm.openStubs)}
                </Link>
                {line.journal && (
                  <Link
                    href={journalHref(org, line.journal)}
                    className="font-semibold text-fg-link underline"
                  >
                    {fm(gm.openJournal, { number: String(line.journal_number ?? "") })}
                  </Link>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
