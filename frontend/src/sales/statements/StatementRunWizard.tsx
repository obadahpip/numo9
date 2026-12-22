"use client";

/**
 * The statement run wizard (D-07-T12): **1. Choose** — outstanding or activity, the dates, every
 * customer with a balance or the customers chosen from the list (search, select all shown);
 * **2. Preview** — the draft run's rows: who gets a statement, for how much and at which
 * addresses, or why not (statements off, nothing owing, nobody to email); **3. Send** — up to 20
 * now, more as a background job this page follows until it ends, then the result per customer.
 */
import { Button, Input, Skeleton, formatMoney, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useEffect, useId, useMemo, useState } from "react";

import { contactsApi, type ContactSummary } from "@/contacts/api";
import { useFormatMessage, type FormatMessage } from "@/i18n";

import { refusalText } from "../reminders/api";
import { statementRunsApi, type RunRow, type StatementKind, type StatementRun } from "./api";
import { srm } from "./messages";

const POLL_MS = 1500;
const field = "flex flex-col gap-1 text-sm font-medium text-fg";
const select = "min-h-touch-target rounded-md border border-border bg-surface px-2 text-sm text-fg";
const today = () => new Date().toISOString().slice(0, 10);
const monthStart = () => `${today().slice(0, 8)}01`;

const REASONS: Record<string, (typeof srm)[keyof typeof srm]> = {
  statements_off: srm.rsStatementsOff,
  no_balance: srm.rsNoBalance,
  no_recipient: srm.rsNoRecipient,
};

function rowStatus(fm: FormatMessage, row: RunRow): string {
  if (row.status === "ready") return fm(srm.ready);
  if (row.status === "sent") return fm(srm.sent);
  const known = row.reason ? REASONS[row.reason] : undefined;
  const reason = known ? fm(known) : (row.reason ?? "");
  return row.status === "failed" ? fm(srm.rowFailed, { reason }) : fm(srm.skipped, { reason });
}

export function StatementRunWizard({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const ids = useId();
  const [kind, setKind] = useState<StatementKind>("outstanding");
  const [asAt, setAsAt] = useState(today);
  const [from, setFrom] = useState(monthStart);
  const [everyone, setEveryone] = useState(true);
  const [chosen, setChosen] = useState<string[]>([]);
  const [includeZero, setIncludeZero] = useState(false);
  const [run, setRun] = useState<StatementRun | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const step = run === null ? 1 : run.status === "draft" ? 2 : 3;

  // A background run: follow it until it ends.
  const runId = run?.id ?? "";
  const running = run?.status === "running";
  useEffect(() => {
    if (!running || !runId) return;
    const timer = setInterval(() => {
      void statementRunsApi
        .get(org, runId)
        .then((r) => r.status === 200 && setRun(r.body))
        .catch(() => undefined);
    }, POLL_MS);
    return () => clearInterval(timer);
  }, [org, runId, running]);

  const preview = async () => {
    if (busy) return;
    if (!everyone && chosen.length === 0) return setError(fm(srm.chooseSome));
    setBusy(true);
    setError("");
    try {
      const r = await statementRunsApi.create(org, {
        kind,
        as_at: asAt,
        ...(kind === "activity" ? { from } : {}),
        contacts: everyone ? [] : chosen,
        include_zero: includeZero,
      });
      if (r.status === 201) setRun(r.body);
      else setError(refusalText(r.body, fm(srm.failed)));
    } catch {
      setError(fm(srm.failed));
    } finally {
      setBusy(false);
    }
  };

  const send = async () => {
    if (!run || busy) return;
    setBusy(true);
    setError("");
    try {
      const r = await statementRunsApi.send(org, run.id);
      if (r.status === 200 || r.status === 202) setRun(r.body);
      else setError(refusalText(r.body, fm(srm.failed)));
    } catch {
      setError(fm(srm.failed));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-5" data-statement-wizard="">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex max-w-prose flex-col gap-1">
          <h1 className="text-xl font-semibold text-fg">{fm(srm.title)}</h1>
          <p className="max-w-3xl text-sm text-fg-muted">{fm(srm.intro)}</p>
        </div>
        <Link href={`/o/${org}/sales/reminders`} className="text-sm text-fg-link underline">
          {fm(srm.remindersLink)}
        </Link>
      </header>
      <ol aria-label={fm(srm.stepsLabel)} className="flex flex-wrap gap-4 text-sm">
        {[srm.stepChoose, srm.stepPreview, srm.stepSend].map((label, index) => (
          <li
            key={label.id}
            aria-current={step === index + 1 ? "step" : undefined}
            className={step === index + 1 ? "font-semibold text-fg" : "text-fg-muted"}
          >
            {fm(label)}
          </li>
        ))}
      </ol>
      {error ? (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      ) : null}

      {step === 1 ? (
        <section
          aria-labelledby={`${ids}-choose`}
          className="flex flex-col gap-4 rounded-md border border-border p-4"
        >
          <h2 id={`${ids}-choose`} className="sr-only">
            {fm(srm.stepChoose)}
          </h2>
          <div className="flex flex-wrap items-end gap-3">
            <label className={field}>
              {fm(srm.kind)}
              <select
                className={select}
                value={kind}
                onChange={(e) => setKind(e.target.value as StatementKind)}
              >
                <option value="outstanding">{fm(srm.outstanding)}</option>
                <option value="activity">{fm(srm.activity)}</option>
              </select>
            </label>
            {kind === "activity" ? (
              <label className={field}>
                {fm(srm.from)}
                <Input type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
              </label>
            ) : null}
            <label className={field}>
              {kind === "activity" ? fm(srm.to) : fm(srm.asAt)}
              <Input type="date" value={asAt} onChange={(e) => setAsAt(e.target.value)} />
            </label>
          </div>
          <fieldset className="flex flex-col gap-2 text-sm text-fg">
            <legend className="mb-1 font-medium">{fm(srm.who)}</legend>
            <label className="flex items-center gap-2">
              <input
                type="radio"
                name={`${ids}-who`}
                checked={everyone}
                onChange={() => setEveryone(true)}
              />
              {fm(srm.allWithBalance)}
            </label>
            <label className="flex items-center gap-2">
              <input
                type="radio"
                name={`${ids}-who`}
                checked={!everyone}
                onChange={() => setEveryone(false)}
              />
              {fm(srm.chosen)}
            </label>
          </fieldset>
          {everyone ? null : <CustomerPicker org={org} chosen={chosen} onChange={setChosen} />}
          <label className="flex items-center gap-2 text-sm text-fg">
            <input
              type="checkbox"
              checked={includeZero}
              onChange={(e) => setIncludeZero(e.target.checked)}
            />
            {fm(srm.includeZero)}
          </label>
          <div>
            <Button onClick={() => void preview()} disabled={busy}>
              {fm(srm.next)}
            </Button>
          </div>
        </section>
      ) : null}

      {run && step === 2 ? (
        <section aria-labelledby={`${ids}-preview`} className="flex flex-col gap-3">
          <h2 id={`${ids}-preview`} className="text-base font-semibold text-fg">
            {fm(srm.stepPreview)}
          </h2>
          <p className="text-sm text-fg" data-run-summary="">
            {fm(srm.summary, {
              ready: run.ready_count ?? 0,
              skipped: (run.preview ?? []).length - (run.ready_count ?? 0),
            })}
          </p>
          <RunTable rows={run.preview ?? []} caption={fm(srm.previewTitle)} />
          <div className="flex gap-2">
            <Button variant="secondary" onClick={() => setRun(null)} disabled={busy}>
              {fm(srm.back)}
            </Button>
            <Button onClick={() => void send()} disabled={busy || !run.ready_count}>
              {busy ? fm(srm.sending) : fm(srm.send, { count: run.ready_count ?? 0 })}
            </Button>
          </div>
        </section>
      ) : null}

      {run && step === 3 ? (
        <section aria-labelledby={`${ids}-sent`} className="flex flex-col gap-3">
          <h2 id={`${ids}-sent`} className="text-base font-semibold text-fg">
            {fm(srm.stepSend)}
          </h2>
          <p role="status" className="text-sm text-fg" data-run-result="">
            {run.status === "running"
              ? fm(srm.running)
              : fm(srm.done, {
                  sent: run.sent_count,
                  skipped: run.skipped_count,
                  failed: run.failed_count,
                })}
          </p>
          {run.status === "failed" ? (
            <p role="alert" className="text-sm text-fg-danger">
              {fm(srm.runFailed)}
            </p>
          ) : null}
          {run.status === "running" ? <Skeleton className="h-24" /> : null}
          {run.results?.length ? <RunTable rows={run.results} caption={fm(srm.stepSend)} /> : null}
          <div>
            <Button variant="secondary" onClick={() => setRun(null)}>
              {fm(srm.another)}
            </Button>
          </div>
        </section>
      ) : null}
    </div>
  );
}

function RunTable({ rows, caption }: Readonly<{ rows: RunRow[]; caption: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm" data-run-rows="">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="text-left text-xs text-fg-muted">
            <th scope="col">{fm(srm.colCustomer)}</th>
            <th scope="col" className="text-right">
              {fm(srm.colDue)}
            </th>
            <th scope="col">{fm(srm.colTo)}</th>
            <th scope="col">{fm(srm.colStatus)}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.contact} data-run-row={row.status}>
              <td>{row.name}</td>
              <td className="text-right tabular-nums">
                {row.amount_due ? formatMoney(row.amount_due, { locale }) : ""}
              </td>
              <td className="break-all">{(row.recipients ?? []).join(", ")}</td>
              <td>{rowStatus(fm, row)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** The customers to choose from: search, tick, select all shown. */
function CustomerPicker({
  org,
  chosen,
  onChange,
}: Readonly<{ org: string; chosen: string[]; onChange: (ids: string[]) => void }>) {
  const fm = useFormatMessage();
  const [customers, setCustomers] = useState<ContactSummary[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [text, setText] = useState("");
  useEffect(() => {
    void contactsApi
      .list(org, { role: "customer", status: "active" })
      .then((r) => (r.status === 200 ? setCustomers(r.body.results) : setFailed(true)))
      .catch(() => setFailed(true));
  }, [org]);
  const shown = useMemo(() => {
    const wanted = text.trim().toLowerCase();
    return (customers ?? []).filter(
      (c) => !wanted || `${c.display_name} ${c.number}`.toLowerCase().includes(wanted),
    );
  }, [customers, text]);
  const set = new Set(chosen);
  if (failed)
    return (
      <p role="alert" className="text-sm text-fg-danger">
        {fm(srm.customersFailed)}
      </p>
    );
  if (customers === null) return <Skeleton className="h-32" />;
  return (
    <div className="flex flex-col gap-2" data-customer-picker="">
      <div className="flex flex-wrap items-end gap-2">
        <label className={field}>
          {fm(srm.search)}
          <Input type="search" value={text} onChange={(e) => setText(e.target.value)} />
        </label>
        <Button
          size="sm"
          variant="secondary"
          onClick={() => onChange([...new Set([...chosen, ...shown.map((c) => c.id)])])}
        >
          {fm(srm.selectAll)}
        </Button>
        <Button size="sm" variant="ghost" onClick={() => onChange([])}>
          {fm(srm.clear)}
        </Button>
        <span className="text-sm text-fg-muted" data-chosen-count="">
          {fm(srm.selected, { count: chosen.length })}
        </span>
      </div>
      <ul className="max-h-72 overflow-y-auto rounded-md border border-border p-2">
        {shown.map((c) => (
          <li key={c.id}>
            <label className="flex min-h-touch-target items-center gap-2 text-sm text-fg">
              <input
                type="checkbox"
                checked={set.has(c.id)}
                onChange={(e) =>
                  onChange(e.target.checked ? [...chosen, c.id] : chosen.filter((x) => x !== c.id))
                }
              />
              {c.display_name}
            </label>
          </li>
        ))}
      </ul>
    </div>
  );
}
