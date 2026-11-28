"use client";

/**
 * The apply panel of an approved supplier credit (E-03-T09): the shared credit apply panel
 * (`@/documents/credits/ApplyCreditPanel`, also the credit notes', D-06-T09) over the supplier's
 * bills awaiting payment — its amount split over two bills in one step (E-03-T06 checks the same
 * limits on the server).
 */
import { useCallback } from "react";

import { ApplyCreditPanel, type OpenDocument } from "@/documents/credits/ApplyCreditPanel";
import { firstError } from "@/documents/recurring/RecurringParts";
import { useFormatMessage } from "@/i18n";

import { supplierCreditsApi, type SupplierCredit } from "./api";
import { scm } from "./messages";

export function ApplyPanel({
  org,
  credit,
  onApplied,
}: Readonly<{ org: string; credit: SupplierCredit; onApplied: (credit: SupplierCredit) => void }>) {
  const fm = useFormatMessage();
  const load = useCallback(
    async (): Promise<OpenDocument[]> => {
      const r = await supplierCreditsApi.bills(org, credit.id);
      return r.status === 200
        ? r.body.results.map((bill) => ({ ...bill, secondary: bill.supplier_invoice_no }))
        : [];
    },
    // The credit's version: reload the bills once it has been applied or refunded.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [org, credit.id, credit.version],
  );
  return (
    <ApplyCreditPanel
      remaining={credit.remaining}
      load={load}
      apply={async (rows) => {
        const result = await supplierCreditsApi.apply(org, credit.id, {
          applications: rows.map((row) => ({ bill: row.id, amount: row.amount })),
        });
        if (result.status !== 200) return firstError(result.body) ?? fm(scm.failed);
        onApplied(result.body);
        return null;
      }}
      labels={{
        title: fm(scm.applyTitle),
        hint: fm(scm.applyHint),
        none: fm(scm.applyNone),
        document: fm(scm.applyBill),
        due: fm(scm.applyDue),
        owed: fm(scm.applyOwed),
        amount: fm(scm.applyAmount),
        amountFor: (bill) => fm(scm.applyAmountFor, { bill }),
        total: (amount) => fm(scm.applyTotal, { amount }),
        overDocument: (bill, owed) => fm(scm.applyOverBill, { bill, owed }),
        overCredit: (left) => fm(scm.applyOverCredit, { left }),
        remaining: (amount) => fm(scm.remaining, { amount }),
        button: fm(scm.applyButton),
        busy: fm(scm.busy),
        applied: (count) => fm(scm.applied, { count }),
      }}
    />
  );
}
