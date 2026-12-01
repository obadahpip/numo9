"use client";

/**
 * A loan's detail page (FN-01-T14 shell, FN-02-T15): tabs **Terms** (the loan editor) and
 * **Schedule** (summary tiles, the principal vs interest chart, the amortisation table,
 * recalculation and what-if — FN-02).
 * `?tab=schedule` opens the schedule; the choice is kept in the URL so it can be shared.
 */
import { Tabs } from "@numo9/ui";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { useFormatMessage } from "@/i18n";

import { LoanEditor } from "./LoanEditor";
import { LoanSchedule } from "./schedule/LoanSchedule";
import { PrincipalInterestChart } from "./schedule/PrincipalInterestChart";
import { ScheduleActions } from "./schedule/ScheduleActions";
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
  const tab = query.get("tab") === "schedule" ? "schedule" : "terms";
  return (
    <Tabs
      label={fm(sm.tabs)}
      value={tab}
      onValueChange={(value) =>
        router.replace(value === "schedule" ? `${pathname}?tab=schedule` : pathname, {
          scroll: false,
        })
      }
      items={[
        { value: "terms", label: fm(sm.tabTerms), content: <LoanEditor org={org} id={id} /> },
        {
          value: "schedule",
          label: fm(sm.tabSchedule),
          content: (
            <div className="pt-4">
              <LoanSchedule org={org} id={id}>
                {(schedule, reload) => (
                  <>
                    <ScheduleActions org={org} schedule={schedule} onSaved={reload} />
                    {schedule.lines.length ? (
                      <PrincipalInterestChart lines={schedule.lines} currency={schedule.currency} />
                    ) : null}
                  </>
                )}
              </LoanSchedule>
            </div>
          ),
        },
      ]}
    />
  );
}
