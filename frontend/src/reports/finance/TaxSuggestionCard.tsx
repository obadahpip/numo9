"use client";

/**
 * Tax adjustment suggestions (FN-05-T12, wireframe FN-05.3 markers 3–4): on the interest report in
 * the tax book or side by side, the period's not-deductible penalty interest (FN-04 flag) and the
 * draft tax-adjustment journal it needs (tax book only, Fines and penalties, Schedule 1 line 128).
 * "Create draft" makes it once (a second time opens the existing one); a person reviews and posts
 * it in the journal — nothing is posted here.
 */
import { Button, formatMoney, type AppLocale } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useMemo, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { financeReportsApi, type PenaltySuggestion, type Period } from "./api";
import { fim } from "./messages";

export function TaxSuggestionCard({ org, period: given }: { org: string; period: Period }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [data, setData] = useState<PenaltySuggestion | null | "failed">(null);
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState(false);
  const { date_from: dateFrom, date_to: dateTo } = given;
  const period = useMemo(() => ({ date_from: dateFrom, date_to: dateTo }), [dateFrom, dateTo]);

  const load = useCallback(() => {
    let current = true;
    financeReportsApi
      .penalty(org, period)
      .then((answer) => current && setData(answer.status === 200 ? answer.body : "failed"))
      .catch(() => current && setData("failed"));
    return () => {
      current = false;
    };
  }, [org, period]);

  useEffect(() => load(), [load]);

  if (data === "failed")
    return (
      <p role="alert" className="text-sm text-fg-danger">
        {fm(fim.failed)}
      </p>
    );
  if (!data) return <div aria-busy="true" className="h-20 rounded-lg bg-surface-muted" />;
  const money = (value: string) => formatMoney(value, { locale });
  const nothing = Number(data.amount) <= 0;
  return (
    <section
      aria-labelledby="tax-suggestions"
      data-tax-suggestions=""
      className="flex flex-col gap-2 rounded-lg border border-border p-4"
    >
      <h2 id="tax-suggestions" className="text-base font-semibold text-fg">
        {fm(fim.suggestionHeading)}
      </h2>
      {nothing ? (
        <p className="text-sm text-fg-muted">{fm(fim.suggestionNone)}</p>
      ) : (
        <>
          <p className="text-sm font-medium text-fg">
            {fm(fim.suggestionPenalty, { amount: money(data.amount) })}
          </p>
          <p className="text-sm text-fg-muted">
            {fm(fim.suggestionWhat, { date: data.date_to, line: data.schedule1_line })}
          </p>
          <ul className="text-sm text-fg">
            {data.lines.map((line) => (
              <li key={`${line.account}-${line.debit}`}>
                {fm(fim.suggestionLine, {
                  side: Number(line.debit) > 0 ? "debit" : "credit",
                  account: line.account,
                  amount: money(Number(line.debit) > 0 ? line.debit : line.credit),
                })}
              </li>
            ))}
          </ul>
          {created ? (
            <p role="status" className="text-sm text-fg-success">
              {fm(fim.created)}
            </p>
          ) : null}
          {data.existing ? (
            <Link
              className="text-sm text-fg-link underline"
              href={`/o/${org}/accounting/journals/${data.existing.id}`}
              data-existing-journal=""
            >
              {fm(fim.existing, { status: data.existing.status })}
            </Link>
          ) : (
            <div>
              <Button
                variant="primary"
                size="sm"
                disabled={busy}
                onClick={() => {
                  setBusy(true);
                  void financeReportsApi
                    .createDraft(org, period)
                    .then((answer) => {
                      if (answer.status === 200 || answer.status === 201) {
                        setData(answer.body);
                        setCreated(answer.status === 201);
                      }
                    })
                    .finally(() => setBusy(false));
                }}
              >
                {fm(fim.createDraft)}
              </Button>
            </div>
          )}
        </>
      )}
    </section>
  );
}
