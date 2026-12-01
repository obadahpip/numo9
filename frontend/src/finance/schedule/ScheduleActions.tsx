"use client";

/**
 * The Schedule tab's recalculation buttons (FN-02-T17): Change rate, Extra payment and Payment
 * holiday, each opening its dialog with the before/after diff. Shown for an active loan's
 * periodic schedule (a draft's terms are edited directly; a line of credit has no schedule to
 * recalculate). `openExtra` lets the what-if slider open the extra-payment dialog pre-filled.
 */
import { Button } from "@numo9/ui";
import { useState } from "react";

import { useFormatMessage } from "@/i18n";

import type { Schedule } from "./api";
import { dm } from "./dialogMessages";
import { RecalculationDialog, type DialogKind } from "./RecalculationDialog";

export interface ExtraPlan {
  amount: string;
  recurring: boolean;
}

export interface ScheduleActionsProps {
  org: string;
  schedule: Schedule;
  onSaved: () => void;
  /** A pre-filled extra payment to open the dialog with (null: closed). */
  plan?: ExtraPlan | null;
  onPlanHandled?: () => void;
}

export function canRecalculate(schedule: Schedule): boolean {
  return schedule.kind === "periodic" && schedule.version !== null;
}

export function ScheduleActions({
  org,
  schedule,
  onSaved,
  plan,
  onPlanHandled,
}: ScheduleActionsProps) {
  const fm = useFormatMessage();
  const [kind, setKind] = useState<DialogKind | null>(null);
  const [saved, setSaved] = useState<number | null>(null);
  const today = new Date().toISOString().slice(0, 10);
  const defaultDate = schedule.summary.next_payment_date ?? today;
  const open = kind !== null || Boolean(plan);
  const active: DialogKind = plan ? "extra_payment" : (kind ?? "rate_change");
  if (!canRecalculate(schedule)) return null;
  return (
    <div className="flex flex-col gap-2">
      <div role="group" aria-label={fm(dm.actions)} className="flex flex-wrap gap-2">
        <Button variant="secondary" size="sm" onClick={() => setKind("rate_change")}>
          {fm(dm.openRate)}
        </Button>
        <Button variant="secondary" size="sm" onClick={() => setKind("extra_payment")}>
          {fm(dm.openExtra)}
        </Button>
        <Button variant="secondary" size="sm" onClick={() => setKind("payment_holiday")}>
          {fm(dm.openHoliday)}
        </Button>
      </div>
      <p aria-live="polite" className="text-sm" data-testid="recalculation-saved">
        {saved !== null ? fm(dm.saved, { version: saved }) : null}
      </p>
      <RecalculationDialog
        org={org}
        id={schedule.loan.id}
        kind={active}
        currency={schedule.currency}
        open={open}
        onOpenChange={(next) => {
          if (!next) {
            setKind(null);
            onPlanHandled?.();
          }
        }}
        onSaved={(version) => {
          setSaved(version);
          onSaved();
        }}
        defaultDate={defaultDate}
        initialAmount={plan?.amount ?? ""}
        initialRecurring={plan?.recurring ?? false}
      />
    </div>
  );
}
