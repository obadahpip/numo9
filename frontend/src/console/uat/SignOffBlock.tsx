"use client";

/**
 * UAT sign-off block (T-02-T05), under the sheet: delivery date and the deemed-acceptance date
 * it starts (Agreement 7.4), the exports (XLSX / PDF of exactly the rows on screen, with the
 * evidence index and this block), and the decision-maker's signature — typed full name, today's
 * date, "accepted" or "accepted with minor defects" with the list the client accepts (7.5).
 * Once signed it shows who signed, when and the decision; the rows become read-only.
 */
import { Button, Input, formatDate } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import {
  exportUrl,
  signRun,
  updateRun,
  type ApiErrorBody,
  type RowFilters,
  type UatRunDetail,
} from "./api";
import { s } from "./signoffMessages";

export interface SignOffBlockProps {
  run: UatRunDetail;
  filters: RowFilters;
  onChange: () => void;
}

export function SignOffBlock({ run, filters, onChange }: SignOffBlockProps) {
  const fm = useFormatMessage();
  const locale = useLocale() as "en-CA" | "fr-CA";
  const ids = {
    heading: useId(),
    delivered: useId(),
    name: useId(),
    decision: useId(),
    minor: useId(),
    error: useId(),
  };
  const [delivered, setDelivered] = useState(run.delivered_at ?? "");
  const [name, setName] = useState("");
  const [decision, setDecision] = useState<"signed" | "accepted_minor">("signed");
  const [minor, setMinor] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const day = (iso: string) => formatDate(iso as never, { locale });
  const signedStatus = run.status === "signed" || run.status === "accepted_minor";
  const fail = (body: unknown) =>
    setError((body as ApiErrorBody | undefined)?.detail ?? fm(s.failed));

  const sign = async () => {
    setBusy(true);
    const result = await signRun(run.id, {
      name,
      decision,
      minor_defects: decision === "accepted_minor" ? minor : "",
    });
    setBusy(false);
    if (result.status === 200) {
      setError(null);
      onChange();
    } else fail(result.body);
  };

  return (
    <section
      aria-labelledby={ids.heading}
      className="flex flex-col gap-4 rounded-lg border-2 border-border-strong p-4"
      data-signoff=""
    >
      <h2 id={ids.heading} className="text-lg font-semibold text-fg">
        {fm(s.title)}
      </h2>
      <div className="flex flex-wrap gap-2">
        <a
          className="n9-press rounded-[0.8125rem] border border-border px-3 py-1 text-sm font-semibold bg-surface hover:border-tone-line hover:bg-surface-muted"
          href={exportUrl(run.id, "xlsx", filters)}
        >
          {fm(s.exportXlsx)}
        </a>
        <a
          className="n9-press rounded-[0.8125rem] border border-border px-3 py-1 text-sm font-semibold bg-surface hover:border-tone-line hover:bg-surface-muted"
          href={exportUrl(run.id, "pdf", filters)}
        >
          {fm(s.exportPdf)}
        </a>
        <span className="self-center text-xs text-fg-muted">{fm(s.exportHint)}</span>
      </div>

      <dl className="grid gap-2 text-sm md:grid-cols-2">
        <div>
          <dt className="font-semibold">{fm(s.delivered)}</dt>
          <dd>{run.delivered_at ? day(run.delivered_at) : fm(s.notRecorded)}</dd>
        </div>
        <div>
          <dt className="font-semibold">{fm(s.deemed)}</dt>
          <dd>{run.deemed_acceptance_on ? day(run.deemed_acceptance_on) : fm(s.notRecorded)}</dd>
        </div>
      </dl>

      {signedStatus && run.signed_at ? (
        <p className="text-sm" data-signature="">
          {fm(run.status === "signed" ? s.signedLine : s.signedMinorLine, {
            name: run.signed_name,
            date: formatDate(new Date(run.signed_at), { locale, timeZone: "America/Toronto" }),
          })}
          {run.minor_defects ? (
            <span className="mt-1 block whitespace-pre-line">{run.minor_defects}</span>
          ) : null}
        </p>
      ) : null}

      {run.can_sign ? (
        <>
          <form
            className="flex flex-wrap items-end gap-2"
            onSubmit={async (event) => {
              event.preventDefault();
              const result = await updateRun(run.id, { delivered_at: delivered || null });
              if (result.status === 200) onChange();
              else fail(result.body);
            }}
          >
            <div className="grid gap-1">
              <label htmlFor={ids.delivered} className="text-sm font-semibold">
                {fm(s.delivered)}
              </label>
              <Input
                id={ids.delivered}
                type="date"
                value={delivered}
                onChange={(event) => setDelivered(event.target.value)}
              />
            </div>
            <Button size="sm" type="submit">
              {fm(s.saveDelivered)}
            </Button>
          </form>

          <form
            className="flex flex-col gap-3"
            onSubmit={(event) => {
              event.preventDefault();
              void sign();
            }}
          >
            <fieldset className="flex flex-col gap-1">
              <legend className="text-sm font-semibold">{fm(s.decision)}</legend>
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="radio"
                  name={ids.decision}
                  checked={decision === "signed"}
                  onChange={() => setDecision("signed")}
                />
                {fm(s.accept)}
              </label>
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="radio"
                  name={ids.decision}
                  checked={decision === "accepted_minor"}
                  onChange={() => setDecision("accepted_minor")}
                />
                {fm(s.acceptMinor)}
              </label>
            </fieldset>
            {decision === "accepted_minor" ? (
              <div className="grid gap-1">
                <label htmlFor={ids.minor} className="text-sm font-semibold">
                  {fm(s.minor)}
                </label>
                <textarea
                  id={ids.minor}
                  rows={3}
                  className="rounded border border-border-strong bg-surface p-2 text-sm"
                  value={minor}
                  onChange={(event) => setMinor(event.target.value)}
                />
              </div>
            ) : null}
            <div className="grid max-w-md gap-1">
              <label htmlFor={ids.name} className="text-sm font-semibold">
                {fm(s.name)}
              </label>
              <Input
                id={ids.name}
                autoComplete="name"
                value={name}
                aria-describedby={error ? ids.error : undefined}
                onChange={(event) => setName(event.target.value)}
              />
              <span className="text-xs text-fg-muted">
                {fm(s.dateLine, { date: formatDate(new Date(), { locale }) })}
              </span>
            </div>
            <div>
              <Button type="submit" variant="primary" loading={busy} disabled={!name.trim()}>
                {fm(s.sign)}
              </Button>
            </div>
          </form>
        </>
      ) : !signedStatus ? (
        <p className="text-sm text-fg-muted">{fm(s.waiting)}</p>
      ) : null}
      {error ? (
        <p id={ids.error} role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
    </section>
  );
}
