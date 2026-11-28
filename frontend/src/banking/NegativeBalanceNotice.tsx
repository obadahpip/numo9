"use client";

/**
 * The app's negative-balance panel (F-07-T07): the design-system `NegativeBalancePanel` with the
 * translated texts, fed by what the API answered — the shortfalls of a refusal
 * (`ledger.journal.negative_cash` → block, `ledger.journal.override_reason_required` → warn) or
 * of a check. Used by the spend / receive and journal forms; the transfer dialog (F-06-T07) and
 * payment forms import it too. Remedies: the server's suggestions for each shortfall (F-07-T06 —
 * a transfer from a funded account, a Shareholder-loan entry), given `org`; the form's own
 * remedies (e.g. "Record money coming in") after them. The panel shows at most two.
 */
import {
  formatMoney,
  NegativeBalancePanel,
  type AppLocale,
  type NegativeBalanceRemedy,
} from "@numo9/ui";
import { useLocale } from "next-intl";

import { useFormatMessage } from "@/i18n";

import type { CashRemedy } from "./api";
import { cash } from "./cashControlMessages";

export type { CashRemedy };

export const NEGATIVE_BLOCK = "ledger.journal.negative_cash";
export const NEGATIVE_WARN = "ledger.journal.override_reason_required";
export const MIN_OVERRIDE_REASON = 10;

export interface NoticeShortfall {
  account: { id: string };
  message: string;
  action?: string;
  remedies?: readonly CashRemedy[];
}

/** Where a suggestion opens: the transfer dialog, or a new journal, pre-filled. */
export function remedyHref(org: string, remedy: CashRemedy): string {
  const base = `/o/${encodeURIComponent(org)}`;
  if (remedy.kind === "transfer") {
    const query = new URLSearchParams({
      from: remedy.from_account.id,
      to: remedy.to_account.id,
      amount: remedy.amount,
      date: remedy.date,
    });
    return `${base}/banking/transfer?${query.toString()}`;
  }
  const [debit, credit] = remedy.lines;
  const query = new URLSearchParams({
    date: remedy.date,
    narration: remedy.narration,
    debit: debit?.account.id ?? "",
    credit: credit?.account.id ?? "",
    amount: remedy.amount,
  });
  return `${base}/accounting/journals/new?${query.toString()}`;
}

function go(href: string, navigate?: (href: string) => void) {
  if (navigate) navigate(href);
  else window.location.assign(href);
}

/** The panel's state for a refusal code, or null when it isn't a negative-balance refusal. */
export function negativeState(code: string | undefined): "warn" | "block" | null {
  if (code === NEGATIVE_BLOCK) return "block";
  if (code === NEGATIVE_WARN) return "warn";
  return null;
}

export interface NegativeBalanceNoticeProps {
  state: "warn" | "block";
  shortfalls: readonly NoticeShortfall[];
  /** The server's explanation, shown instead of the generic text when given. */
  detail?: string;
  remedies?: readonly NegativeBalanceRemedy[];
  /** Warn: the reason field (leave out when the form asks for it elsewhere). */
  reason?: string;
  onReasonChange?: (reason: string) => void;
  /** F-07-T06: given, the shortfalls' suggested remedies become buttons (before `remedies`). */
  org?: string;
  navigate?: (href: string) => void;
}

export function NegativeBalanceNotice({
  state,
  shortfalls,
  detail,
  remedies,
  reason,
  onReasonChange,
  org,
  navigate,
}: NegativeBalanceNoticeProps) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const money = (amount: string) => formatMoney(amount, { locale, currency: "CAD" });
  const suggested: NegativeBalanceRemedy[] = org
    ? shortfalls.flatMap((shortfall) =>
        (shortfall.remedies ?? []).map((remedy, i) => ({
          id: `${shortfall.account.id}-${remedy.kind}-${i}`,
          label:
            remedy.kind === "transfer"
              ? fm(cash.remedyTransfer, {
                  account: remedy.to_account.name,
                  from: remedy.from_account.name,
                  amount: money(remedy.amount),
                })
              : fm(cash.remedyOwnerPaid, {
                  loan: remedy.lines[1]?.account.name ?? "",
                  amount: money(remedy.amount),
                }),
          onSelect: () => go(remedyHref(org, remedy), navigate),
        })),
      )
    : [];
  return (
    <NegativeBalancePanel
      state={state}
      title={fm(cash.title)}
      shortfalls={shortfalls.map((s) => ({ id: s.account.id, message: s.message }))}
      body={detail ?? fm(state === "block" ? cash.blockBody : cash.warnBody)}
      overrider={fm(cash.overrider)}
      remedies={[...suggested, ...(remedies ?? [])]}
      remediesLabel={fm(cash.remedies)}
      reason={reason}
      onReasonChange={onReasonChange}
      reasonLabel={fm(cash.reason)}
      reasonHint={fm(cash.reasonHint, { min: MIN_OVERRIDE_REASON })}
      minReason={MIN_OVERRIDE_REASON}
    />
  );
}
