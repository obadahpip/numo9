"use client";

/**
 * Lender statement match (FN-03-T11 screen, wireframe FN-03.4): upload the lender's CSV or Excel
 * statement, or type its rows in from a PDF, and see where it differs from the schedule — per
 * payment date the lender's and the schedule's interest, principal and balance; a row that differs
 * by more than 0.01 has a bar, a tint and its differences in words ("Balance +2.25"), and the first
 * one is summarised in the §3.5 wording. Rows only one side has are listed apart. Nothing posts
 * from here; "Mark reviewed" records that someone looked.
 */
import { Badge, Button, Input, formatDate, formatMoney } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";

import { useFormatMessage } from "@/i18n";
import type { AppLocale } from "@/i18n/locales";

import { postingsApi, type Figure, type StatementResult, type TypedRow } from "./api";
import { pm } from "./messages";

const FIGURES: Figure[] = ["interest", "principal", "balance"];
const DATE_EXAMPLE = "2027-02-01";
const TYPED: (keyof TypedRow)[] = ["date", "payment", "interest", "principal", "balance"];

function signed(value: string): string {
  return Number(value) > 0 ? `+${value}` : value;
}

export function LenderStatementMatch({ org, id }: { org: string; id: string }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const money = (value: string | null) => (value === null ? "—" : formatMoney(value, { locale }));
  const day = (value: string) => formatDate(value, { locale });
  const file = useRef<HTMLInputElement>(null);
  const [result, setResult] = useState<StatementResult | null>(null);
  const [refusal, setRefusal] = useState("");
  const [busy, setBusy] = useState(false);
  const [typing, setTyping] = useState(false);
  const [rows, setRows] = useState<TypedRow[]>([{ date: "" }]);

  const load = useCallback(async () => {
    const found = await postingsApi.statement(org, id);
    if (found.status === 200) setResult(found.body);
  }, [org, id]);
  useEffect(() => {
    void load();
  }, [load]);

  const done = (status: number, body: StatementResult & { detail?: string }) => {
    setBusy(false);
    if (status === 201) {
      setResult(body);
      setRefusal("");
      setTyping(false);
    } else setRefusal(body.detail ?? "");
  };
  const upload = async () => {
    const chosen = file.current?.files?.[0];
    if (!chosen) return;
    setBusy(true);
    const answer = await postingsApi.uploadStatement(org, id, chosen);
    done(answer.status, answer.body);
  };
  const typed = async () => {
    setBusy(true);
    const answer = await postingsApi.typeStatement(
      org,
      id,
      rows.filter((row) => row.date.trim()),
    );
    done(answer.status, answer.body);
  };
  const reviewed = async () => {
    if (!result?.statement) return;
    const answer = await postingsApi.reviewed(org, id, result.statement.id);
    if (answer.status === 200) setResult({ ...result, statement: answer.body });
  };

  const match = result?.match;
  const statement = result?.statement;
  return (
    <section
      aria-labelledby="lender-statement"
      className="flex flex-col gap-3"
      data-testid="lender-statement"
    >
      <h3 id="lender-statement" className="text-base font-semibold">
        {fm(pm.statementTitle)}
      </h3>
      <p className="text-sm text-fg-muted">{fm(pm.statementIntro)}</p>
      <div className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1 text-sm">
          {fm(pm.statementFile)}
          <input ref={file} type="file" accept=".csv,.xlsx" className="text-sm" />
        </label>
        <Button variant="secondary" loading={busy} onClick={() => void upload()}>
          {fm(pm.upload)}
        </Button>
        <Button variant="ghost" onClick={() => setTyping((open) => !open)} aria-expanded={typing}>
          {fm(pm.typeIn)}
        </Button>
      </div>
      {typing ? (
        <div className="flex flex-col gap-2" data-testid="statement-typing">
          {rows.map((row, index) => (
            <div key={index} className="flex flex-wrap gap-2">
              {TYPED.map((field) => (
                <Input
                  key={field}
                  aria-label={fm(pm.rowLabel, {
                    row: index + 1,
                    field: field === "date" ? fm(pm.colDate) : fm(pm.figure, { figure: field }),
                  })}
                  placeholder={field === "date" ? DATE_EXAMPLE : fm(pm.figure, { figure: field })}
                  value={row[field] ?? ""}
                  numeric={field !== "date"}
                  className="w-36"
                  onChange={(event) =>
                    setRows((all) =>
                      all.map((item, at) =>
                        at === index ? { ...item, [field]: event.target.value } : item,
                      ),
                    )
                  }
                />
              ))}
            </div>
          ))}
          <div className="flex gap-2">
            <Button variant="ghost" onClick={() => setRows((all) => [...all, { date: "" }])}>
              {fm(pm.addRow)}
            </Button>
            <Button variant="secondary" loading={busy} onClick={() => void typed()}>
              {fm(pm.match)}
            </Button>
          </div>
        </div>
      ) : null}
      {refusal ? (
        <p
          role="alert"
          className="rounded-md border border-border-danger bg-surface-danger-subtle p-3 text-sm"
        >
          {refusal}
        </p>
      ) : null}
      {match && statement ? (
        <div className="flex flex-col gap-2" data-testid="statement-result">
          <p className="text-sm text-fg-muted">
            {fm(pm.statementFrom, {
              date: day(statement.statement_date),
              source: fm(pm.sourceName, { source: statement.source }),
            })}
          </p>
          <div
            role="status"
            className={`rounded-md border p-3 text-sm ${match.differences ? "border-border-danger bg-surface-danger-subtle" : "border-border"}`}
            data-testid="statement-summary"
          >
            <strong>{fm(pm.differences, { count: match.differences })}</strong> {match.summary}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm" aria-label={fm(pm.statementTitle)}>
              <thead>
                <tr className="border-b border-border text-left text-fg-muted">
                  <th scope="col" className="p-2">
                    {fm(pm.colDate)}
                  </th>
                  {FIGURES.map((figure) => [
                    <th key={`l-${figure}`} scope="col" className="p-2 text-right">
                      {fm(pm.lender, { figure: fm(pm.figure, { figure }).toLowerCase() })}
                    </th>,
                    <th key={`s-${figure}`} scope="col" className="p-2 text-right">
                      {fm(pm.scheduleFigure, { figure: fm(pm.figure, { figure }).toLowerCase() })}
                    </th>,
                  ])}
                  <th scope="col" className="p-2">
                    {fm(pm.difference)}
                  </th>
                </tr>
              </thead>
              <tbody>
                {match.rows.map((row) => {
                  const flagged = row.differences.length > 0;
                  return (
                    <tr
                      key={row.row}
                      data-differs={flagged ? "true" : undefined}
                      className={`border-b border-border ${flagged ? "border-l-4 border-l-border-danger bg-surface-danger-subtle" : ""}`}
                    >
                      <td className="p-2">{day(row.date)}</td>
                      {FIGURES.map((figure) => [
                        <td key={`l-${figure}`} className="p-2 text-right tabular-nums">
                          {money(row.lender[figure])}
                        </td>,
                        <td key={`s-${figure}`} className="p-2 text-right tabular-nums">
                          {money(row.schedule ? row.schedule[figure] : null)}
                        </td>,
                      ])}
                      <td className="p-2">
                        {row.schedule === null ? (
                          <Badge tone="neutral">{fm(pm.notInSchedule)}</Badge>
                        ) : (
                          row.differences
                            .map((d) =>
                              fm(pm.differenceText, {
                                figure: fm(pm.figure, { figure: d.figure }),
                                amount: signed(d.difference),
                              }),
                            )
                            .join(" · ")
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {match.not_on_statement.length ? (
            <p className="text-sm text-fg-muted">
              {fm(pm.notOnStatement, {
                count: match.not_on_statement.length,
                list: match.not_on_statement.map((line) => line.n).join(", "),
              })}
            </p>
          ) : null}
          <div className="flex items-center gap-3">
            {statement.reviewed_at ? (
              <Badge tone="success">
                {fm(pm.reviewedOn, { date: day(statement.reviewed_at.slice(0, 10)) })}
              </Badge>
            ) : (
              <Button variant="secondary" onClick={() => void reviewed()}>
                {fm(pm.reviewed)}
              </Button>
            )}
          </div>
        </div>
      ) : null}
    </section>
  );
}
