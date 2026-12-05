"use client";

/** One report's page (K-01-T13…T15): the runner, with the drill drawer and the layout editor.
 * A tax report's figure (G-05-T10) opens the tax detail for its code, or its document; a
 * Budget vs actual budget figure (K-04-T07) opens the budget lines behind it. The adjusted trial
 * balance (K-10-T07) has its own screen. A loan figure of a finance report (FN-05-T12) shows the
 * loan's schedule lines above its journal lines. */
import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { AdjustedTrialBalance } from "./adjusted/AdjustedTrialBalance";
import { ADJUSTED_TB_SLUG } from "./adjusted/api";
import { BudgetLinesDrawer, budgetDrill } from "./budgets/BudgetPanel";
import { DrillDrawer, drillQuery } from "./DrillDrawer";
import { loanOf } from "./finance/api";
import { LoanScheduleDrill } from "./finance/LoanScheduleDrill";
import { LayoutEditor } from "./LayoutEditor";
import { ReportRunner } from "./ReportRunner";
import { taxDrillHref } from "./tax/TaxPanel";

function Navigate({ href, onDone }: { href: string; onDone: () => void }) {
  const router = useRouter();
  useEffect(() => {
    router.push(href);
    onDone();
  }, [router, href, onDone]);
  return null;
}

/** K-08-T12: the tax-purpose statements have their own screen (explanation rows, tax popover). */
const NOOP = () => undefined;
const TAX_STATEMENTS: Record<string, string> = {
  "tax-income-statement": "income-statement",
  "tax-balance-sheet": "balance-sheet",
};

export function ReportScreen({ org, slug }: { org: string; slug: string }) {
  // K-10-T07: the adjusted trial balance has its own screen (drawer, chips, post selected).
  if (slug === ADJUSTED_TB_SLUG) return <AdjustedTrialBalance org={org} />;
  const statement = TAX_STATEMENTS[slug];
  if (statement) {
    return (
      <Navigate
        href={`/o/${org}/reports/tax-statements/${statement}/${new Date().getFullYear()}`}
        onDone={NOOP}
      />
    );
  }
  return (
    <ReportRunner
      org={org}
      slug={slug}
      renderDrill={(target, body, close) => {
        const tax = taxDrillHref(org, target.row);
        const budget = budgetDrill(drillQuery(target));
        if (budget)
          return (
            <BudgetLinesDrawer
              org={org}
              budget={budget.budget}
              params={budget.params}
              onClose={close}
            />
          );
        // FN-05-T12: a loan figure of a finance report also shows the loan's schedule lines.
        const loan = loanOf(target.row.drill);
        const query = drillQuery(target);
        return tax ? (
          <Navigate href={tax} onDone={close} />
        ) : (
          <DrillDrawer
            org={org}
            report={slug}
            target={target}
            body={body}
            onClose={close}
            extra={
              loan ? (
                <LoanScheduleDrill
                  org={org}
                  loan={loan}
                  range={{ from: query.from, to: query.to }}
                />
              ) : undefined
            }
          />
        );
      }}
      renderLayoutEditor={({ report, body, params, close, reload }) => (
        <LayoutEditor
          org={org}
          report={report}
          body={body}
          params={params}
          onClose={close}
          onSaved={(layout) => reload(layout || undefined)}
        />
      )}
    />
  );
}
