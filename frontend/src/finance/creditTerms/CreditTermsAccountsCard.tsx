"use client";

/**
 * Credit terms accounts card of the Finance settings (FN-04-T11, wireframe FN-04.4 markers 7–9):
 * the five accounts credit-terms postings go to — discount received, discount allowed, interest
 * income, interest expense, penalties (not deductible). Each select offers the accounts its role
 * accepts (from the API) and "Default: <account>" (nothing mapped: the chart's default posts).
 * Save sends the changed roles; a refused account shows under its field. The last change comes
 * from the audit log, with a link to the history. At `/o/:org/finance/settings`.
 */
import { Button } from "@numo9/ui";
import Link from "next/link";
import { useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import {
  creditTermsApi,
  type CreditTermsAccounts,
  type CreditTermsRole,
  type MappingRefusal,
} from "./accountsApi";
import { am } from "./accountsMessages";

const SELECT = "min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg";

type Values = Partial<Record<CreditTermsRole, string>>;

function valuesOf(data: CreditTermsAccounts): Values {
  return Object.fromEntries(data.accounts.map((row) => [row.role, row.account?.id ?? ""]));
}

export function CreditTermsAccountsCard({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const ids = useId();
  const [data, setData] = useState<CreditTermsAccounts | null>(null);
  const [values, setValues] = useState<Values>({});
  const [failed, setFailed] = useState("");
  const [errors, setErrors] = useState<Partial<Record<CreditTermsRole, string>>>({});
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    void creditTermsApi.accounts(org).then((r) => {
      if (r.status !== 200) {
        const detail = (r.body as MappingRefusal | null)?.detail;
        setFailed(detail || fm(am.unavailable));
        return;
      }
      setData(r.body);
      setValues(valuesOf(r.body));
    });
  }, [org, fm]);

  if (failed) {
    return (
      <p role="alert" className="text-sm text-fg-danger">
        {failed}
      </p>
    );
  }
  if (!data) return null;

  const save = async () => {
    setErrors({});
    setStatus("");
    const before = valuesOf(data);
    const changes: Partial<Record<CreditTermsRole, string | null>> = {};
    for (const row of data.accounts) {
      const now = values[row.role] ?? "";
      if (now !== (before[row.role] ?? "")) changes[row.role] = now || null;
    }
    setBusy(true);
    const r = await creditTermsApi.save(org, changes);
    setBusy(false);
    if (r.status === 200) {
      setData(r.body);
      setValues(valuesOf(r.body));
      setStatus(fm(am.saved));
      return;
    }
    const refusal = (r.body ?? {}) as MappingRefusal;
    const found: Partial<Record<CreditTermsRole, string>> = {};
    for (const [role, messages] of Object.entries(refusal.errors ?? {})) {
      if (messages?.[0]) found[role as CreditTermsRole] = messages[0];
    }
    setErrors(found);
    setStatus("");
    if (!Object.keys(found).length) setStatus(refusal.detail || fm(am.failed));
  };

  const history = new URLSearchParams({
    object_type: "finance.FinanceSettings",
    from: "2000-01-01",
  });

  return (
    <section
      aria-labelledby={`${ids}-title`}
      className="flex max-w-2xl flex-col gap-4 rounded-lg border border-border bg-surface p-6"
      data-credit-terms-accounts=""
    >
      <div className="flex flex-col gap-1">
        <h2 id={`${ids}-title`} className="text-lg font-semibold text-fg">
          {fm(am.title)}
        </h2>
        <p className="text-sm text-fg-muted">{fm(am.intro)}</p>
      </div>
      {data.accounts.map((row) => {
        const field = `${ids}-${row.role}`;
        const error = errors[row.role];
        return (
          <div key={row.role} className="flex flex-col gap-1">
            <label htmlFor={field} className="text-sm font-semibold text-fg">
              {fm(am[row.role])}
            </label>
            <select
              id={field}
              className={SELECT}
              value={values[row.role] ?? ""}
              aria-invalid={error ? true : undefined}
              aria-describedby={error ? `${field}-error` : undefined}
              onChange={(e) => setValues({ ...values, [row.role]: e.target.value })}
            >
              <option value="">
                {row.default
                  ? fm(am.useDefault, { account: `${row.default.code} ${row.default.name}` })
                  : fm(am.noDefault)}
              </option>
              {row.choices.map((choice) => (
                <option key={choice.id} value={choice.id}>
                  {choice.code} {choice.name}
                </option>
              ))}
            </select>
            {error ? (
              <p id={`${field}-error`} className="text-sm text-fg-danger">
                {error}
              </p>
            ) : null}
          </div>
        );
      })}
      <p className="text-sm text-fg-muted">{fm(am.types)}</p>
      {Object.keys(errors).length ? (
        <p role="alert" className="text-sm text-fg-danger">
          {fm(am.failed)}
        </p>
      ) : null}
      {status ? (
        <p role="status" className="text-sm text-fg-success">
          {status}
        </p>
      ) : null}
      <div className="flex flex-wrap items-center justify-between gap-3">
        {data.last_change ? (
          <p className="flex flex-wrap gap-x-2 text-sm text-fg-muted" data-last-change="">
            <span>
              {fm(am.lastChange, { date: new Date(data.last_change.at), who: data.last_change.by })}
            </span>
            <Link
              href={`/o/${org}/settings/audit-log?${history.toString()}`}
              className="font-semibold underline underline-offset-2"
            >
              {fm(am.history)}
            </Link>
          </p>
        ) : (
          <span />
        )}
        <Button variant="primary" disabled={busy} onClick={() => void save()}>
          {fm(am.save)}
        </Button>
      </div>
    </section>
  );
}

export function FinanceSettingsHeading() {
  const fm = useFormatMessage();
  return <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(am.pageTitle)}</h1>;
}
