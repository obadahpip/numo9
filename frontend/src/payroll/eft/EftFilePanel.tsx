"use client";

/**
 * Step 5 — "Download direct-deposit file" (N-06-T10), shown in the result card of a posted run.
 *
 * Bank selector (the payroll EFT originators, IDs masked), the summary — number of deposits,
 * total, due date (the pay date) — who is left out (cheque, no net pay) and who blocks the file
 * (bank details missing or not verified), then **Create direct-deposit file**. Once created: the
 * file number, who / when, the checksum to compare with the bank's and the download link (a plain
 * same-origin link: the browser saves the file; the server counts and audits it). **Create
 * again…** asks for a reason (the bank rejected the file) and takes a new file creation number.
 * Refusals are shown as the server words them.
 */
import { Button } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { formatDay, formatMoney } from "../runs/format";
import { eftApi, type EftPerson, type EftRefusal, type EftSummary } from "./eftApi";
import { em } from "./messages";

interface Props {
  org: string;
  runId: string;
  /** The person may create / download (``payroll.eft.generate``; the run's post permission). */
  canGenerate: boolean;
}

function refusalText(body: unknown): string {
  const refusal = (body ?? {}) as EftRefusal;
  const lines = [refusal.detail ?? ""];
  for (const problem of refusal.problems ?? []) {
    const text =
      problem.message ?? (problem.name ? `${problem.name} — ${problem.reason_label}` : "");
    if (text && !lines.includes(text)) lines.push(text);
  }
  return lines.filter(Boolean).join(" ");
}

export function EftFilePanel({ org, runId, canGenerate }: Readonly<Props>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const id = useId();
  const [summary, setSummary] = useState<EftSummary | null>(null);
  const [failed, setFailed] = useState(false);
  const [originator, setOriginator] = useState<string>("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [same, setSame] = useState(false);
  const [again, setAgain] = useState(false);
  const [reason, setReason] = useState("");
  const money = (value: string) => formatMoney(locale, value);

  const load = useCallback(async () => {
    const answer = await eftApi.summary(org, runId);
    if (answer.status !== 200) {
      setFailed(true);
      return;
    }
    setSummary(answer.body);
    setOriginator((current) => current || answer.body.originator || "");
  }, [org, runId]);

  useEffect(() => {
    void load();
  }, [load]);

  const create = async (regenerate: boolean) => {
    if (busy) return;
    setBusy(true);
    setError("");
    const answer = await eftApi.generate(org, runId, {
      originator: originator || null,
      regenerate,
      reason: regenerate ? reason.trim() : "",
    });
    setBusy(false);
    if (answer.status === 200 || answer.status === 201) {
      const body = answer.body as EftSummary;
      setSame(body.created === false);
      setSummary(body);
      setAgain(false);
      setReason("");
      return;
    }
    setError(refusalText(answer.body) || fm(em.unavailable));
  };

  const person = (row: EftPerson) =>
    fm(em.person, { name: row.name, reason: row.reason_label, net: money(row.net) });

  return (
    <section
      id="eft-file"
      data-eft-panel
      aria-labelledby={`${id}-title`}
      className="flex flex-col gap-3 rounded-md border border-border p-3"
    >
      <h3 id={`${id}-title`} className="text-base font-semibold text-fg">
        {fm(em.title)}
      </h3>
      {failed ? (
        <p role="alert" className="text-sm text-fg-danger">
          {fm(em.unavailable)}
        </p>
      ) : summary === null ? (
        <p role="status" className="text-sm text-fg-muted">
          {fm(em.loading)}
        </p>
      ) : !summary.posted ? (
        <p className="text-sm text-fg-muted">{fm(em.notPosted)}</p>
      ) : (
        <>
          <p className="text-sm text-fg-muted">{fm(em.intro)}</p>
          {summary.originators.length === 0 ? (
            <p className="text-sm text-fg">{fm(em.noBank)}</p>
          ) : (
            <div className="flex flex-col gap-1">
              <label htmlFor={`${id}-bank`} className="text-sm font-medium text-fg">
                {fm(em.bank)}
              </label>
              <select
                id={`${id}-bank`}
                value={originator}
                disabled={summary.file !== null && !again}
                onChange={(event) => setOriginator(event.target.value)}
                className="min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg"
              >
                {summary.originators.map((row) => (
                  <option key={row.id} value={row.id}>
                    {fm(em.bankOption, { name: row.name, originator: row.originator_id })}
                  </option>
                ))}
              </select>
            </div>
          )}
          <ul aria-label={fm(em.summaryLabel)} className="flex flex-wrap gap-4 text-sm text-fg">
            <li data-eft-count>{fm(em.summaryCount, { count: summary.count })}</li>
            <li data-eft-total>{fm(em.summaryTotal, { total: money(summary.total) })}</li>
            <li data-eft-due>{fm(em.summaryDue, { date: formatDay(locale, summary.due_date) })}</li>
          </ul>
          {summary.blocking.length > 0 && (
            <div className="flex flex-col gap-1" data-eft-blocking>
              <h4 className="text-sm font-semibold text-fg-danger">{fm(em.blockingTitle)}</h4>
              <ul className="list-disc pl-5 text-sm text-fg">
                {summary.blocking.map((row) => (
                  <li key={row.worker}>{person(row)}</li>
                ))}
              </ul>
            </div>
          )}
          {summary.excluded.length > 0 && (
            <div className="flex flex-col gap-1" data-eft-excluded>
              <h4 className="text-sm font-semibold text-fg">{fm(em.excludedTitle)}</h4>
              <ul className="list-disc pl-5 text-sm text-fg-muted">
                {summary.excluded.map((row) => (
                  <li key={row.worker}>{person(row)}</li>
                ))}
              </ul>
            </div>
          )}
          {summary.file ? (
            <div className="flex flex-col gap-2" data-eft-file>
              <p className="text-sm text-fg">
                {fm(em.ready, {
                  number: String(summary.file.file_creation_number).padStart(4, "0"),
                  name: summary.file.originator.name,
                  date: formatDay(locale, summary.file.creation_date),
                  by: summary.file.created_by ?? "—",
                  count: summary.file.payment_count,
                  total: money(summary.file.total),
                })}
              </p>
              {same && (
                <p role="status" className="text-sm text-fg-muted">
                  {fm(em.sameFile)}
                </p>
              )}
              <p className="break-all font-mono text-xs text-fg-muted">
                {fm(em.checksum, { sha: summary.file.sha256 })}
              </p>
              <div className="flex flex-wrap items-center gap-3">
                {canGenerate && (
                  <a
                    href={eftApi.downloadUrl(org, runId)}
                    download={summary.file.file_name}
                    className="font-semibold text-fg-link underline"
                  >
                    {fm(em.download, { name: summary.file.file_name })}
                  </a>
                )}
                <span className="text-sm text-fg-muted">
                  {fm(em.downloads, { count: summary.file.download_count })}
                </span>
                {canGenerate && !again && (
                  <Button onClick={() => setAgain(true)}>{fm(em.recreate)}</Button>
                )}
              </div>
              {again && (
                <form
                  className="flex flex-col gap-2"
                  onSubmit={(event) => {
                    event.preventDefault();
                    void create(true);
                  }}
                >
                  <label htmlFor={`${id}-reason`} className="text-sm font-medium text-fg">
                    {fm(em.reason)}
                  </label>
                  <input
                    id={`${id}-reason`}
                    value={reason}
                    onChange={(event) => setReason(event.target.value)}
                    className="min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg"
                  />
                  <p className="text-xs text-fg-muted">
                    {fm(em.recreateNote, { number: summary.next_file_number ?? "" })}
                  </p>
                  <div>
                    <Button type="submit" variant="primary" disabled={busy || !reason.trim()}>
                      {busy ? fm(em.creating) : fm(em.recreateConfirm)}
                    </Button>
                  </div>
                </form>
              )}
            </div>
          ) : (
            <div className="flex flex-wrap items-center gap-3">
              <Button
                variant="primary"
                disabled={
                  !canGenerate || busy || summary.originators.length === 0 || summary.count === 0
                }
                onClick={() => void create(false)}
                aria-describedby={canGenerate ? undefined : `${id}-perm`}
              >
                {busy ? fm(em.creating) : fm(em.create)}
              </Button>
              {!canGenerate && (
                <p id={`${id}-perm`} className="text-sm text-fg-muted">
                  {fm(em.noPermission)}
                </p>
              )}
            </div>
          )}
          {error && (
            <p role="alert" className="text-sm font-medium text-fg-danger">
              {error}
            </p>
          )}
        </>
      )}
    </section>
  );
}
