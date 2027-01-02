"use client";

/**
 * A loan's detail page (FN-01-T14 shell, FN-02-T15, FN-03-T14): tabs **Terms** (the loan
 * editor), **Schedule** (summary tiles, the principal vs interest chart, the amortisation table,
 * recalculation and what-if — FN-02) and **Postings** (overdue / held / upcoming / posted
 * payments, post now, the lender statement match — FN-03).
 * `?tab=schedule` / `?tab=postings` open them; the choice is kept in the URL so it can be shared.
 */
import { Skeleton, Tabs } from "@numo9/ui";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { loansApi, type Loan } from "./api";
import { LoanEditor, LoanHeader } from "./LoanEditor";
import { ScheduleExtras } from "./ScheduleExtras";
import { LenderStatementMatch } from "./postings/LenderStatementMatch";
import { LoanBankLines } from "./postings/LoanSuggestionCard";
import { LoanPostings } from "./postings/LoanPostings";
import { pm } from "./postings/messages";
import { LoanSchedule } from "./schedule/LoanSchedule";
import { sm } from "./schedule/messages";

export interface LoanDetailProps {
  org: string;
  id: string;
}

export function LoanDetail({ org, id }: LoanDetailProps) {
  const fm = useFormatMessage();
  const router = useRouter();
  const pathname = usePathname();
  const query = useSearchParams();
  const asked = query.get("tab");
  const tab = asked === "schedule" || asked === "postings" ? asked : "terms";
  const [loan, setLoan] = useState<Loan | null>(null);
  // The editor tells the loan while it is open; another tab asks for it, for the title.
  const ask = tab !== "terms" && !loan;
  useEffect(() => {
    if (!ask) return;
    void loansApi.get(org, id).then((result) => {
      if (result.status === 200 && result.body.id) setLoan(result.body);
    });
  }, [ask, org, id]);
  return (
    <div className="flex flex-col gap-3">
      {loan ? <LoanHeader org={org} title={loan.label} /> : <Skeleton className="h-10 max-w-md" />}
      <Tabs
        label={fm(sm.tabs)}
        value={tab}
        onValueChange={(value) =>
          router.replace(value === "terms" ? pathname : `${pathname}?tab=${value}`, {
            scroll: false,
          })
        }
        items={[
          {
            value: "terms",
            label: fm(sm.tabTerms),
            content: <LoanEditor org={org} id={id} onLoan={setLoan} />,
          },
          {
            value: "schedule",
            label: fm(sm.tabSchedule),
            content: (
              <div className="pt-4">
                <LoanSchedule org={org} id={id}>
                  {(schedule, reload) => (
                    <ScheduleExtras org={org} schedule={schedule} reload={reload} />
                  )}
                </LoanSchedule>
              </div>
            ),
          },
          {
            value: "postings",
            label: fm(pm.tab),
            content: (
              <div className="pt-4">
                <LoanPostings org={org} id={id}>
                  {(_postings, reload) => (
                    <>
                      <LoanBankLines org={org} id={id} onConfirmed={reload} />
                      <LenderStatementMatch org={org} id={id} />
                    </>
                  )}
                </LoanPostings>
              </div>
            ),
          },
        ]}
      />
    </div>
  );
}
