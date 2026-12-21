"use client";

/**
 * Rate-change, extra-payment and payment-holiday dialogs (FN-02-T17, wireframes FN-02.3 / FN-02.4):
 * the change on the left, its effect underneath, calculated by the server as you type
 * (`recalculate/preview`, nothing saved): which payments stay unchanged (posted, before the
 * change), the totals before → after with the difference (payments, total interest, payoff date)
 * and the changed payments, highlighted with a bar and named in text (changed / no longer needed),
 * long runs collapsed. **Save version** commits it (`recalculate`, a new schedule version with the
 * reason) and the schedule reloads.
 */
import { Button, Dialog, Input, RadioGroup, formatDate, formatMoney } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useId, useMemo, useState } from "react";

import { useFormatMessage } from "@/i18n";
import type { AppLocale } from "@/i18n/locales";

import {
  scheduleApi,
  type EventKind,
  type Recalculation,
  type RecalculationInput,
  type ScheduleRefusal,
} from "./api";
import { dm } from "./dialogMessages";

export type DialogKind = Exclude<EventKind, "restructure">;

export interface RecalculationDialogProps {
  org: string;
  id: string;
  kind: DialogKind;
  currency: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Called after a version is saved (the schedule reloads). */
  onSaved: (version: number) => void;
  /** Default date: the next payment. */
  defaultDate: string;
  /** Pre-filled extra payment (the what-if slider's "Make it a plan"). */
  initialAmount?: string;
  initialRecurring?: boolean;
}

const SHOWN_CHANGES = 12;
const DEBOUNCE_MS = 300;

function firstError(body: ScheduleRefusal): string {
  if (typeof body.detail === "string") return body.detail;
  for (const value of Object.values(body)) {
    if (Array.isArray(value) && typeof value[0] === "string") return value[0];
  }
  return "";
}

export function RecalculationDialog({
  org,
  id,
  kind,
  currency,
  open,
  onOpenChange,
  onSaved,
  defaultDate,
  initialAmount = "",
  initialRecurring = false,
}: RecalculationDialogProps) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [rate, setRate] = useState("");
  const [date, setDate] = useState(defaultDate);
  const [amount, setAmount] = useState(initialAmount);
  const [recurring, setRecurring] = useState(initialRecurring);
  const [skip, setSkip] = useState("1");
  const [reason, setReason] = useState("");
  const [preview, setPreview] = useState<Recalculation | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [reasonError, setReasonError] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    setDate(defaultDate);
    setAmount(initialAmount);
    setRecurring(initialRecurring);
    setRate("");
    setSkip("1");
    setReason("");
    setPreview(null);
    setError("");
    setReasonError("");
  }, [open, defaultDate, initialAmount, initialRecurring]);

  const input = useMemo<RecalculationInput | null>(() => {
    if (!date) return null;
    if (kind === "rate_change") {
      return rate.trim() ? { kind, date, new_rate: rate.trim() } : null;
    }
    if (kind === "extra_payment") {
      const value = amount.replace(/[\s,$]/g, "");
      return Number(value) > 0 ? { kind, date, amount: value, recurring } : null;
    }
    const count = Number(skip);
    return Number.isInteger(count) && count >= 1 ? { kind, date, payments: count } : null;
  }, [kind, date, rate, amount, recurring, skip]);

  useEffect(() => {
    if (!open || !input) {
      setPreview(null);
      return;
    }
    let live = true;
    setLoading(true);
    const timer = window.setTimeout(() => {
      void scheduleApi.preview(org, id, input).then((result) => {
        if (!live) return;
        setLoading(false);
        if (result.status === 200) {
          setPreview(result.body);
          setError("");
        } else {
          setPreview(null);
          setError(firstError(result.body));
        }
      });
    }, DEBOUNCE_MS);
    return () => {
      live = false;
      window.clearTimeout(timer);
    };
  }, [open, input, org, id]);

  const save = async () => {
    if (!input) return;
    if (!reason.trim()) {
      setReasonError(fm(dm.reasonRequired));
      return;
    }
    setSaving(true);
    const result = await scheduleApi.commit(org, id, { ...input, reason: reason.trim() });
    setSaving(false);
    if (result.status === 201 && result.body.version) {
      onSaved(result.body.version.version);
      onOpenChange(false);
    } else {
      setError(firstError(result.body));
    }
  };

  const money = (value: string) => formatMoney(value, { locale, currency });
  const date_ = (value: string | null) => (value ? formatDate(value, { locale }) : "—");
  const title =
    kind === "rate_change"
      ? fm(dm.titleRate)
      : kind === "extra_payment"
        ? fm(dm.titleExtra)
        : fm(dm.titleHoliday);
  const field = (name: string) => `${ids}-${name}`;

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={title}
      description={fm(dm.description)}
      closeLabel={fm(dm.close)}
      size="lg"
      footer={
        <>
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            {fm(dm.cancel)}
          </Button>
          <Button onClick={() => void save()} loading={saving} disabled={!preview || saving}>
            {saving ? fm(dm.saving) : fm(dm.save)}
          </Button>
        </>
      }
    >
      <div className="grid gap-3 sm:grid-cols-2">
        {kind === "rate_change" ? (
          <div className="flex flex-col gap-1">
            <label htmlFor={field("rate")} className="text-sm font-medium">
              {fm(dm.newRate)}
            </label>
            <Input
              id={field("rate")}
              value={rate}
              onChange={(e) => setRate(e.target.value)}
              inputMode="decimal"
              aria-describedby={field("rate-hint")}
            />
            <p id={field("rate-hint")} className="text-xs text-fg-muted">
              {fm(dm.newRateHint)}
            </p>
          </div>
        ) : null}
        {kind === "extra_payment" ? (
          <>
            <div className="flex flex-col gap-1 sm:col-span-2">
              <span id={field("kind")} className="text-sm font-medium">
                {fm(dm.kind)}
              </span>
              <RadioGroup
                aria-labelledby={field("kind")}
                value={recurring ? "recurring" : "once"}
                onValueChange={(value) => setRecurring(value === "recurring")}
                options={[
                  { value: "once", label: fm(dm.once) },
                  { value: "recurring", label: fm(dm.recurring) },
                ]}
              />
            </div>
            <div className="flex flex-col gap-1">
              <label htmlFor={field("amount")} className="text-sm font-medium">
                {fm(dm.amount)}
              </label>
              <Input
                id={field("amount")}
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                inputMode="decimal"
                numeric
              />
            </div>
          </>
        ) : null}
        {kind === "payment_holiday" ? (
          <div className="flex flex-col gap-1">
            <label htmlFor={field("skip")} className="text-sm font-medium">
              {fm(dm.skipCount)}
            </label>
            <Input
              id={field("skip")}
              type="number"
              min={1}
              max={12}
              value={skip}
              onChange={(e) => setSkip(e.target.value)}
              aria-describedby={field("skip-hint")}
            />
            <p id={field("skip-hint")} className="text-xs text-fg-muted">
              {fm(dm.holidayHint)}
            </p>
          </div>
        ) : null}
        <div className="flex flex-col gap-1">
          <label htmlFor={field("date")} className="text-sm font-medium">
            {kind === "rate_change"
              ? fm(dm.effective)
              : kind === "extra_payment"
                ? fm(dm.withPayment)
                : fm(dm.firstSkipped)}
          </label>
          <Input
            id={field("date")}
            type="date"
            value={date}
            onChange={(e) => setDate(e.target.value)}
          />
        </div>
        <div className="flex flex-col gap-1 sm:col-span-2">
          <label htmlFor={field("reason")} className="text-sm font-medium">
            {fm(dm.reason)}
          </label>
          <Input
            id={field("reason")}
            value={reason}
            onChange={(e) => {
              setReason(e.target.value);
              setReasonError("");
            }}
            invalid={Boolean(reasonError)}
            aria-describedby={`${field("reason-hint")}${reasonError ? ` ${field("reason-error")}` : ""}`}
          />
          <p id={field("reason-hint")} className="text-xs text-fg-muted">
            {fm(dm.reasonHint)}
          </p>
          {reasonError ? (
            <p id={field("reason-error")} role="alert" className="text-xs text-fg-danger">
              {reasonError}
            </p>
          ) : null}
        </div>
      </div>

      <section aria-labelledby={field("effect")} className="mt-4" data-testid="recalculation-diff">
        <h3 id={field("effect")} className="text-sm font-semibold">
          {fm(dm.effect)}
        </h3>
        <p aria-live="polite" className="text-sm text-fg-muted">
          {loading ? fm(dm.previewing) : !input ? fm(dm.fillIn) : null}
        </p>
        {error ? (
          <p role="alert" className="text-sm text-fg-danger">
            {error}
          </p>
        ) : null}
        {preview ? <Diff preview={preview} money={money} date={date_} /> : null}
      </section>
    </Dialog>
  );
}

function Diff({
  preview,
  money,
  date,
}: {
  preview: Recalculation;
  money: (value: string) => string;
  date: (value: string | null) => string;
}) {
  const fm = useFormatMessage();
  const { diff } = preview;
  const saved = Number(diff.interest_saved);
  const days = diff.delta.payoff_days;
  const shown = diff.changes.slice(0, SHOWN_CHANGES);
  return (
    <div className="mt-2 flex flex-col gap-3">
      <p className="text-sm" data-testid="diff-kept">
        {fm(dm.kept, { count: preview.kept, from: preview.from_n })}
      </p>
      <div className="relative overflow-x-auto" data-table-scroll="">
        <table className="w-full text-sm" data-testid="diff-totals">
          <thead>
            <tr>
              <th scope="col" className="text-start">
                {fm(dm.colWhat)}
              </th>
              <th scope="col" className="text-end">
                {fm(dm.colBefore)}
              </th>
              <th scope="col" className="text-end">
                {fm(dm.colAfter)}
              </th>
              <th scope="col" className="text-end">
                {fm(dm.colDifference)}
              </th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row" className="text-start font-normal">
                {fm(dm.totalsPayment)}
              </th>
              <td className="text-end tabular-nums">{diff.before.count}</td>
              <td className="text-end tabular-nums">{diff.after.count}</td>
              <td className="text-end tabular-nums">{diff.delta.count}</td>
            </tr>
            <tr>
              <th scope="row" className="text-start font-normal">
                {fm(dm.totalsInterest)}
              </th>
              <td className="text-end tabular-nums">{money(diff.before.total_interest)}</td>
              <td className="text-end tabular-nums">{money(diff.after.total_interest)}</td>
              <td className="text-end tabular-nums">{money(diff.delta.total_interest)}</td>
            </tr>
            <tr>
              <th scope="row" className="text-start font-normal">
                {fm(dm.totalsPayoff)}
              </th>
              <td className="text-end tabular-nums">{date(diff.before.payoff_date)}</td>
              <td className="text-end tabular-nums">{date(diff.after.payoff_date)}</td>
              <td className="text-end tabular-nums">
                {days === null
                  ? fm(dm.none)
                  : days < 0
                    ? fm(dm.payoffSooner, { days: -days })
                    : fm(dm.payoffDays, { days })}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p className="text-sm font-semibold" data-testid="diff-interest">
        {saved >= 0
          ? fm(dm.interestSaved, { amount: money(diff.interest_saved) })
          : fm(dm.interestAdded, { amount: money(String(-saved)) })}
      </p>
      <div className="relative overflow-x-auto" data-table-scroll="">
        <table className="w-full text-sm" aria-label={fm(dm.changedRows)}>
          <thead>
            <tr>
              <th scope="col" className="text-end">
                {fm(dm.colNumber)}
              </th>
              <th scope="col" className="text-start">
                {fm(dm.colDate)}
              </th>
              <th scope="col" className="text-end">
                {fm(dm.colPayment)}
              </th>
              <th scope="col" className="text-end">
                {fm(dm.colInterest)}
              </th>
              <th scope="col" className="text-start">
                {fm(dm.colChange)}
              </th>
            </tr>
          </thead>
          <tbody>
            {shown.map((change) => {
              const line = change.after ?? change.before!;
              const pair = (field: "payment" | "interest") =>
                change.before && change.after
                  ? fm(dm.beforeAfter, {
                      before: money(change.before[field]),
                      after: money(change.after[field]),
                    })
                  : money(line[field]);
              return (
                <tr key={change.n} className="border-s-4 border-border-strong">
                  <td className="ps-2 text-end tabular-nums">{change.n}</td>
                  <td>{date(line.date)}</td>
                  <td className="text-end tabular-nums">{pair("payment")}</td>
                  <td className="text-end tabular-nums">{pair("interest")}</td>
                  <td>{fm(dm.changeKind, { kind: change.kind })}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {diff.changes.length > SHOWN_CHANGES ? (
        <p className="text-xs text-fg-muted">
          {fm(dm.moreChanges, { count: diff.changes.length - SHOWN_CHANGES })}
        </p>
      ) : null}
    </div>
  );
}
