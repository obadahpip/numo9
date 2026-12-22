"use client";

/**
 * Leave tab of the employee profile (M-03-T14, wireframe m03-322):
 *
 * - **balance cards**, one per leave policy that applies (`GET …/leave/balances?worker=`): the
 *   balance in days and hours, pending requests and what remains available, how it accrues and
 *   the employment-standards rule it follows (flagged while the client hasn't confirmed it), and
 *   the next change by years of service ("6 % and 3 weeks from Mar 12, 2027 (5 years)");
 * - the **ledger** of the chosen policy and year (`…/balances/statement`): every entry with its
 *   source (pay period, request, year end, person's reason), days, hours, the running balance
 *   (balance = sum of entries) and who made it; adjustments have a **History** button opening
 *   their audit record;
 * - **Adjust balance…** (people with `hr.leave.edit`): a drawer with days or hours (either sign),
 *   the effective date and a required reason (`POST …/leave/adjustments`) — the new entry appears
 *   in the ledger and in the audit log. Entries are never edited (append-only).
 */
import { Button, Drawer } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useState, type ReactNode } from "react";

import { RecordHistory } from "@/audit/RecordHistory";
import { useFormatMessage } from "@/i18n";
import { pm } from "@/people/messages";
import { myPermissions } from "@/search/api";

import {
  errorText,
  leaveApi,
  type BalanceRow,
  type Entitlement,
  type LedgerEntry,
  type StatementAnswer,
} from "./api";
import { TYPE_ICON } from "./calendarModel";
import { longDate, shortDate, today } from "./dates";
import { lbm, lcm, lm } from "./messages";

export interface LeaveBalancesTabProps {
  org: string;
  worker: { id: string; display_name: string };
  /** First year offered in the ledger (default: 4 years before this one). */
  years?: number[];
}

const field = "min-h-11 rounded-md border border-border-strong bg-surface px-3 font-normal";

export function LeaveBalancesTab({ org, worker, years }: Readonly<LeaveBalancesTabProps>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const ids = {
    policy: useId(),
    year: useId(),
    amount: useId(),
    effective: useId(),
    reason: useId(),
  };
  const thisYear = Number(today().slice(0, 4));
  const yearOptions = years ?? [0, 1, 2, 3, 4].map((n) => thisYear - n);
  const [rows, setRows] = useState<BalanceRow[]>([]);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [attempt, setAttempt] = useState(0);
  const [policy, setPolicy] = useState("");
  const [year, setYear] = useState<number>(thisYear);
  const [statement, setStatement] = useState<StatementAnswer | null>(null);
  const [canAdjust, setCanAdjust] = useState(false);
  const [adjusting, setAdjusting] = useState(false);
  const [form, setForm] = useState({
    unit: "days" as "days" | "hours",
    amount: "",
    effective: today(),
    reason: "",
  });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState("");

  const loadBalances = useCallback(async () => {
    const r = await leaveApi.balances(org, { worker: worker.id });
    if (r.status === 200) {
      setRows(r.body.results);
      setPolicy((current) => current || r.body.results[0]?.policy.id || "");
      setState("ready");
    } else setState("error");
  }, [org, worker.id]);

  const loadStatement = useCallback(async () => {
    if (!policy) return;
    const r = await leaveApi.statement(org, worker.id, policy, year || undefined);
    setStatement(r.status === 200 ? r.body : null);
  }, [org, worker.id, policy, year]);

  useEffect(() => {
    void loadBalances();
  }, [loadBalances, attempt]);

  useEffect(() => {
    void loadStatement();
  }, [loadStatement]);

  useEffect(() => {
    void myPermissions(org).then((keys) =>
      setCanAdjust(keys === null || keys.has("hr.leave.edit")),
    );
  }, [org]);

  const current = rows.find((r) => r.policy.id === policy);
  const days = (value: string) => fm(lm.days, { days: value, count: Math.abs(Number(value)) });
  const signed = (value: string) => (Number(value) > 0 ? `+${value}` : value);

  const method = (row: BalanceRow) => {
    const e = row.entitlement;
    const kind = e?.pct ? "pct" : e?.per_hour ? "hour" : e?.annual_days ? "grant" : "none";
    return fm(lbm.method, {
      method: kind,
      pct: e?.pct ?? "",
      rate: e?.per_hour ?? "",
      days: e?.annual_days ?? "",
      rule: e?.rule ? jurisdictionName(e.rule.jurisdiction) : "none",
    });
  };

  const jurisdictionName = (code: string) =>
    code === "FED" ? fm(lcm.federal) : fm(pm.province, { code });

  const next = (e: Entitlement | undefined) => {
    const step = e?.next_step;
    if (!step) return fm(lbm.noNext);
    const what = fm(lbm.nextWhat, {
      pct: step.pct ?? "none",
      weeks: step.weeks ?? "none",
      both: step.pct && step.weeks ? "yes" : "no",
      days: step.days ?? "none",
    });
    return fm(lbm.next, { what, date: shortDateYear(step.on), years: step.years });
  };

  const shortDateYear = (iso: string) =>
    new Intl.DateTimeFormat(locale, {
      month: "short",
      day: "numeric",
      year: "numeric",
      timeZone: "UTC",
    }).format(new Date(`${iso}T00:00:00Z`));

  const source = (entry: LedgerEntry): string => {
    if (entry.kind === "adjustment") return entry.reason;
    const key = entry.source;
    const accrual = /^accrual:(\d{4}-\d{2}-\d{2}):(\d{4}-\d{2}-\d{2})$/.exec(key);
    if (accrual)
      return fm(lbm.sourceAccrual, {
        from: shortDate(accrual[1]!, locale),
        to: shortDate(accrual[2]!, locale),
      });
    const grant = /^grant:(\d{4})$/.exec(key);
    if (grant) return fm(lbm.sourceGrant, { year: grant[1]! });
    if (key.startsWith("request:"))
      return fm(lbm.sourceRequest, { cancel: key.includes(":cancel:") ? "yes" : "no" });
    const yearEnd = /^(?:carry_over|expiry):(\d{4})/.exec(key);
    if (yearEnd) return fm(lbm.sourceCarry, { year: yearEnd[1]! });
    return entry.reason || key;
  };

  const save = async () => {
    const found: Record<string, string> = {};
    const amount = Number(form.amount.replace(",", ".").replace("−", "-"));
    if (!form.amount.trim() || !Number.isFinite(amount) || amount === 0)
      found.amount = fm(lbm.amountRequired);
    if (!form.reason.trim()) found.reason = fm(lbm.reasonRequired);
    setErrors(found);
    if (Object.keys(found).length || !current) return;
    setSaving(true);
    const result = await leaveApi.adjust(org, {
      worker: worker.id,
      policy: current.policy.id,
      days: form.unit === "days" ? String(amount) : null,
      hours: form.unit === "hours" ? String(amount) : null,
      effective_date: form.effective || undefined,
      reason: form.reason.trim(),
    });
    setSaving(false);
    if (result.status === 201) {
      const made = result.body as LedgerEntry & { balance: BalanceRow };
      setNotice(
        fm(lbm.saved, {
          days: signed(made.days),
          count: Math.abs(Number(made.days)),
          balance: days(made.balance.days),
        }),
      );
      setAdjusting(false);
      setForm((f) => ({ ...f, amount: "", reason: "" }));
      if (form.effective.slice(0, 4) !== String(year) && year)
        setYear(Number(form.effective.slice(0, 4)));
      void loadBalances();
      void loadStatement();
      return;
    }
    const body = result.body;
    const mapped: Record<string, string> = {};
    for (const [key, target] of [
      ["reason", "reason"],
      ["days", "amount"],
      ["hours", "amount"],
      ["effective_date", "effective"],
    ] as const) {
      const text = errorText(body, key);
      if (text) mapped[target] = text;
    }
    if (!Object.keys(mapped).length) mapped.form = errorText(body) || String(result.status);
    setErrors(mapped);
  };

  if (state === "loading") return <p role="status">{fm(lbm.loading)}</p>;
  if (state === "error")
    return (
      <div role="alert" className="flex flex-col gap-2">
        <p>{fm(lbm.failed)}</p>
        <div>
          <Button size="sm" onClick={() => setAttempt((n) => n + 1)}>
            {fm(lbm.retry)}
          </Button>
        </div>
      </div>
    );
  if (!rows.length) return <p className="text-sm text-fg-muted">{fm(lbm.empty)}</p>;

  const error = (key: string): ReactNode =>
    errors[key] ? (
      <span id={`${key}-error`} className="text-sm font-normal text-fg-danger" data-error={key}>
        {errors[key]}
      </span>
    ) : null;

  return (
    <div className="flex flex-col gap-5" data-leave-tab={worker.id}>
      <p role="status" aria-live="polite" className="text-sm">
        {notice}
      </p>
      <ul aria-label={fm(lbm.cards)} className="grid gap-4 md:grid-cols-3">
        {rows.map((row) => (
          <li
            key={row.policy.id}
            className={`flex flex-col gap-1 rounded-lg border p-4 ${
              row.policy.id === policy ? "border-border-strong" : "border-border"
            }`}
            data-balance={row.policy.id}
          >
            <h3 className="text-sm font-semibold">
              <span aria-hidden="true">{TYPE_ICON[row.policy.leave_type]} </span>
              {row.policy.name}
            </h3>
            <p className={`text-2xl font-semibold ${Number(row.days) < 0 ? "text-fg-danger" : ""}`}>
              {days(row.days)}
            </p>
            <p className="text-xs text-fg-muted">{fm(lm.hours, { hours: row.hours })}</p>
            {Number(row.pending) ? (
              <p className="text-xs">
                {fm(lbm.pending, { days: days(row.pending), available: days(row.available) })}
              </p>
            ) : null}
            <p className="text-xs text-fg-muted">{method(row)}</p>
            <p className="text-xs text-fg-muted">{next(row.entitlement)}</p>
            {row.entitlement?.rule && !row.entitlement.rule.client_confirmed ? (
              <p className="text-xs text-fg-warning">{fm(lbm.unconfirmed)}</p>
            ) : null}
          </li>
        ))}
      </ul>

      <section className="flex flex-col gap-3" aria-labelledby={`${ids.policy}-heading`}>
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h3 id={`${ids.policy}-heading`} className="font-semibold">
            {fm(lbm.ledger, { policy: current?.policy.name ?? "" })}
          </h3>
          <div className="flex flex-wrap items-end gap-3">
            <label htmlFor={ids.policy} className="grid gap-1 text-sm font-medium">
              {fm(lbm.policy)}
              <select
                id={ids.policy}
                value={policy}
                onChange={(event) => setPolicy(event.target.value)}
                className={field}
              >
                {rows.map((row) => (
                  <option key={row.policy.id} value={row.policy.id}>
                    {row.policy.name}
                  </option>
                ))}
              </select>
            </label>
            <label htmlFor={ids.year} className="grid gap-1 text-sm font-medium">
              {fm(lbm.year)}
              <select
                id={ids.year}
                value={String(year)}
                onChange={(event) => setYear(Number(event.target.value))}
                className={field}
              >
                {yearOptions.map((y) => (
                  <option key={y} value={String(y)}>
                    {y}
                  </option>
                ))}
                <option value="0">{fm(lbm.allYears)}</option>
              </select>
            </label>
            {canAdjust ? (
              <Button
                variant="secondary"
                onClick={() => {
                  setErrors({});
                  setAdjusting(true);
                }}
              >
                {fm(lbm.adjust)}
              </Button>
            ) : null}
          </div>
        </div>
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full border-collapse text-sm" data-ledger="">
            <thead>
              <tr className="border-b border-border-strong">
                {[
                  lbm.date,
                  lbm.entry,
                  lbm.source,
                  lbm.days,
                  lbm.hours,
                  lbm.balance,
                  lbm.by,
                  lbm.audit,
                ].map((label) => (
                  <th key={label.id} scope="col" className="p-2 text-start font-medium">
                    {fm(label)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {statement && statement.year ? (
                <tr className="border-b border-border text-fg-muted">
                  <td className="p-2" />
                  <td className="p-2" colSpan={4}>
                    {fm(lbm.broughtForward, { year: statement.year - 1 })}
                  </td>
                  <td className="p-2">{statement.brought_forward.days}</td>
                  <td className="p-2" colSpan={2} />
                </tr>
              ) : null}
              {statement?.results.map((entry) => (
                <tr key={entry.id} className="border-b border-border" data-entry-kind={entry.kind}>
                  <td className="p-2">
                    <time
                      dateTime={entry.effective_date}
                      title={longDate(entry.effective_date, locale)}
                    >
                      {entry.effective_date}
                    </time>
                  </td>
                  <td className="p-2 font-medium">{fm(lbm.kind, { kind: entry.kind })}</td>
                  <td className="p-2 text-fg-muted">{source(entry)}</td>
                  <td className="p-2">{signed(entry.days)}</td>
                  <td className="p-2">{signed(entry.hours)}</td>
                  <td className="p-2">{entry.balance_days}</td>
                  <td className="p-2">{entry.created_by ?? fm(lbm.system)}</td>
                  <td className="p-2">
                    {entry.kind === "adjustment" ? (
                      <RecordHistory
                        org={org}
                        type="leave.LeaveEntry"
                        id={entry.id}
                        label={fm(lbm.historyLabel, {
                          kind: fm(lbm.kind, { kind: entry.kind }),
                          date: entry.effective_date,
                        })}
                      />
                    ) : null}
                  </td>
                </tr>
              ))}
              {statement && !statement.results.length ? (
                <tr>
                  <td colSpan={8} className="p-2 text-fg-muted">
                    {fm(lbm.noEntries)}
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
        <p className="text-xs text-fg-muted">{fm(lbm.appendOnly)}</p>
        {current ? (
          <p className="text-xs text-fg-muted">
            {fm(lbm.perDay, { hours: current.policy.hours_per_day })}
          </p>
        ) : null}
      </section>

      <Drawer
        open={adjusting}
        onOpenChange={setAdjusting}
        title={fm(lbm.adjustTitle, { policy: current?.policy.name ?? "" })}
        closeLabel={fm(lbm.close)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setAdjusting(false)}>
              {fm(lbm.cancel)}
            </Button>
            <Button variant="primary" onClick={() => void save()} disabled={saving}>
              {fm(lbm.save)}
            </Button>
          </>
        }
      >
        <div className="flex flex-col gap-4" data-adjust="">
          <fieldset className="flex flex-col gap-1">
            <legend className="text-sm font-medium">{fm(lbm.unit)}</legend>
            <div className="flex gap-2">
              {(["days", "hours"] as const).map((unit) => (
                <button
                  key={unit}
                  type="button"
                  aria-pressed={form.unit === unit}
                  onClick={() => setForm((f) => ({ ...f, unit }))}
                  className={`min-h-11 rounded-md border border-border-strong px-4 text-sm ${
                    form.unit === unit
                      ? "bg-surface-inverse font-semibold text-fg-inverse"
                      : "bg-surface"
                  }`}
                >
                  {fm(unit === "days" ? lbm.inDays : lbm.inHours)}
                </button>
              ))}
            </div>
          </fieldset>
          <label htmlFor={ids.amount} className="grid gap-1 text-sm font-medium">
            {fm(lbm.amount, { unit: form.unit })}
            <input
              id={ids.amount}
              inputMode="decimal"
              value={form.amount}
              aria-invalid={errors.amount ? true : undefined}
              aria-describedby={errors.amount ? "amount-error" : undefined}
              onChange={(event) => setForm((f) => ({ ...f, amount: event.target.value }))}
              className={field}
            />
            {error("amount")}
          </label>
          <label htmlFor={ids.effective} className="grid gap-1 text-sm font-medium">
            {fm(lbm.effective)}
            <input
              id={ids.effective}
              type="date"
              value={form.effective}
              onChange={(event) => setForm((f) => ({ ...f, effective: event.target.value }))}
              className={field}
            />
            {error("effective")}
          </label>
          <label htmlFor={ids.reason} className="grid gap-1 text-sm font-medium">
            {fm(lbm.reason)}
            <input
              id={ids.reason}
              value={form.reason}
              maxLength={500}
              aria-invalid={errors.reason ? true : undefined}
              aria-describedby={errors.reason ? "reason-error" : undefined}
              onChange={(event) => setForm((f) => ({ ...f, reason: event.target.value }))}
              className={field}
            />
            {error("reason")}
          </label>
          {errors.form ? (
            <p role="alert" className="text-sm text-fg-danger">
              {fm(lbm.saveFailed, { reason: errors.form })}
            </p>
          ) : null}
        </div>
      </Drawer>
    </div>
  );
}
