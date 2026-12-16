// Y-02-T38, Y-02-T39: loans [v2.1] — every figure comes from the backend, the app never
// recomputes a loan:
//   - GET /api/v1/mobile/loans (X-Numo9-Org) — the cards: balance = the FN-01 / FN-03 GL balance of
//     the loan account, rate, next payment (FN-05 schedule summary), interest this financial year
//     (FN-05 interest report), principal repaid and its share (numo9/mobile_home/loans.py);
//   - GET /o/{org}/finance/loans/{id} — the loan (GL balance) and
//     GET /o/{org}/finance/loans/{id}/schedule — the amortisation schedule (FN-02): each line's
//     payment / principal / interest / closing balance and status (posted, scheduled, skipped),
//     and the summary (total interest over the term, payoff date, payments left).
import { useQuery } from "@tanstack/react-query";

import { unwrap, type Schema } from "@/api";
import { orgKey, STALE_TIMES, userKey } from "@/query";
import { useApi } from "@/shell/api";

export type LoanCards = Schema<"MobileLoans">;
export type LoanCard = Schema<"MobileLoanCard">;

export interface ScheduleLine {
  n: number;
  due: string;
  date: string;
  opening: string | null;
  payment: string | null;
  extra: string | null;
  interest: string | null;
  principal: string | null;
  closing: string | null;
  cumulative_interest: string | null;
  status: "scheduled" | "posted" | "skipped" | string;
  negative_amortisation: boolean;
  posted_journal: { id: string; number: number | null; date: string; status: string } | null;
}

export interface ScheduleSummary {
  as_of: string;
  payment: string | null;
  count: number;
  final_payment: string | null;
  payoff_date: string | null;
  total_interest: string | null;
  total_principal: string | null;
  total_paid: string | null;
  total_cost: string | null;
  interest_ytd_calendar: string | null;
  interest_ytd_fiscal: string | null;
  interest_remaining: string | null;
  remaining_payments: number;
  balance: string | null;
  next_payment_date: string | null;
  next_payment: string | null;
}

export interface LoanSchedule {
  loan: { id: string; label: string; status: string };
  currency: string;
  nominal_annual_rate: string;
  kind: "periodic" | "revolving";
  summary: ScheduleSummary;
  lines: ScheduleLine[];
}

export interface LoanDetail {
  id: string;
  label: string;
  name: string;
  direction: "borrowed" | "lent";
  contact: { id: string; name: string } | null;
  currency: string;
  principal: string | null;
  nominal_annual_rate: string;
  balance: string | null;
  status: string;
  is_revolving: boolean;
}

export const loansKey = (org: string) => orgKey(org, "mobile", "loans");
export const loanKey = (org: string, id: string) => orgKey(org, "finance", "loan", id);
export const scheduleKey = (org: string, id: string) =>
  orgKey(org, "finance", "loan", id, "schedule");

export function useLoanCards(org: string | null, enabled = true) {
  const api = useApi();
  return useQuery({
    queryKey: org ? loansKey(org) : userKey("mobile", "loans", "none"),
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/mobile/loans", { params: { header: { "X-Numo9-Org": org as string } } }),
      ),
    enabled: Boolean(org) && enabled,
    staleTime: STALE_TIMES.list,
  });
}

export function useLoan(org: string | null, id: string | undefined) {
  const api = useApi();
  return useQuery({
    queryKey: org && id ? loanKey(org, id) : userKey("finance", "loan", "none"),
    queryFn: async () =>
      (await unwrap(
        api.GET("/api/v1/o/{org}/finance/loans/{public_id}", {
          params: { path: { org: org as string, public_id: id as string } },
        }),
      )) as unknown as LoanDetail,
    enabled: Boolean(org && id),
    staleTime: STALE_TIMES.detail,
  });
}

export function useLoanSchedule(org: string | null, id: string | undefined) {
  const api = useApi();
  return useQuery({
    queryKey: org && id ? scheduleKey(org, id) : userKey("finance", "schedule", "none"),
    queryFn: async () =>
      (await unwrap(
        api.GET("/api/v1/o/{org}/finance/loans/{public_id}/schedule", {
          params: { path: { org: org as string, public_id: id as string } },
        }),
      )) as unknown as LoanSchedule,
    enabled: Boolean(org && id),
    staleTime: STALE_TIMES.detail,
  });
}

/** Past payments (posted lines, newest first) and the lines still ahead (in order). */
export function splitSchedule(lines: readonly ScheduleLine[]) {
  const past = lines.filter((line) => line.status === "posted").reverse();
  const upcoming = lines.filter((line) => line.status !== "posted");
  return { past, upcoming };
}
