"use client";

/**
 * Loans in the portal [v2.1] (O-05-T08, wireframe o05-642): one card per loan — borrowed or
 * lent, balance, next payment, interest since the start of the financial year, the rate — the
 * FN-05 reports' figures (`GET o/<org>/portal/loans`). A role without loans gets an explanation.
 */
import {
  Badge,
  EmptyState,
  ErrorState,
  ExplainPanel,
  formatDate,
  formatMoney,
  Skeleton,
  type AppLocale,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { isGate, portalApi, type GateBody, type PortalLoans as LoanData } from "../api";
import { PortalGate } from "../PortalGate";
import { usePortal } from "../PortalShell";
import { pm } from "./messages";

type State = "loading" | "ready" | "forbidden" | "failed" | "gated";

export function PortalLoans() {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const { org } = usePortal();
  const [data, setData] = useState<LoanData | null>(null);
  const [refusal, setRefusal] = useState<GateBody | null>(null);
  const [state, setState] = useState<State>("loading");

  const load = useCallback(() => {
    setState("loading");
    void portalApi.loans(org).then((answer) => {
      if (isGate(answer.status, answer.body)) {
        setRefusal(answer.body);
        return setState("gated");
      }
      if (answer.status === 403) return setState("forbidden");
      if (answer.status !== 200) return setState("failed");
      setData(answer.body);
      setState("ready");
    });
  }, [org]);
  useEffect(load, [load]);

  if (state === "gated" && refusal) return <PortalGate gate={refusal} />;
  if (state === "forbidden" || state === "gated") {
    return (
      <ExplainPanel
        kind="permission"
        title={fm(pm.loansForbiddenTitle)}
        body={fm(pm.loansForbiddenBody)}
      />
    );
  }
  if (state === "failed") {
    return <ErrorState title={fm(pm.loansLoadFailed)} retryLabel={fm(pm.retry)} onRetry={load} />;
  }
  if (data === null) {
    return (
      <div aria-busy="true">
        <p role="status" className="sr-only">
          {fm(pm.loading)}
        </p>
        <Skeleton className="h-24 w-full" />
      </div>
    );
  }
  return (
    <section aria-labelledby="portal-loans" className="flex flex-col gap-3">
      <h2 id="portal-loans" className="text-lg font-semibold">
        {fm(pm.tabLoans)}
      </h2>
      <p className="text-sm text-fg-muted">
        {fm(pm.loansIntro, { date: formatDate(data.year_start, { locale }) })}
      </p>
      {data.loans.length === 0 ? (
        <EmptyState
          title={fm(pm.noLoans)}
          body={fm(pm.noLoansBody)}
          illustration="documents"
          headingLevel={3}
        />
      ) : (
        <ul className="grid gap-3 md:grid-cols-2">
          {data.loans.map((loan) => {
            const money = (value: string) =>
              formatMoney(value, { locale, currency: loan.currency });
            return (
              <li key={loan.id}>
                <article
                  aria-labelledby={`loan-${loan.id}`}
                  data-loan={loan.id}
                  className="flex flex-col gap-2 rounded-lg border border-border bg-surface p-4"
                >
                  <header className="flex flex-wrap items-center justify-between gap-2">
                    <h3 id={`loan-${loan.id}`} className="font-semibold">
                      <a
                        href={loan.href}
                        className="underline"
                        aria-label={fm(pm.loanOpen, { label: loan.label })}
                      >
                        {loan.label}
                      </a>
                    </h3>
                    <Badge tone="neutral">
                      {fm(loan.direction === "lent" ? pm.loanLent : pm.loanBorrowed)}
                    </Badge>
                  </header>
                  <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-sm">
                    <dt className="text-fg-muted">{fm(pm.loanBalance)}</dt>
                    <dd className="text-right font-semibold tabular-nums">{money(loan.balance)}</dd>
                    <dt className="text-fg-muted">{fm(pm.loanNext)}</dt>
                    <dd className="text-right tabular-nums">
                      {loan.next_payment && loan.next_date
                        ? fm(pm.loanNextValue, {
                            amount: money(loan.next_payment),
                            date: formatDate(loan.next_date, { locale }),
                          })
                        : fm(pm.loanNoNext)}
                    </dd>
                    <dt className="text-fg-muted">{fm(pm.loanInterest)}</dt>
                    <dd className="text-right tabular-nums">{money(loan.interest_ytd)}</dd>
                  </dl>
                  <p className="text-xs text-fg-muted">
                    {fm(pm.loanRate, { rate: Number(loan.rate).toString() })}
                  </p>
                </article>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
