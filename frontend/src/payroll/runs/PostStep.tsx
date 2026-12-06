"use client";

/**
 * Wizard step 5 — Post & pay (N-02-T18, wireframe n02-444).
 *
 * Before posting (an approved run): what posting does, then **Post run…** opens a typed
 * confirmation dialog — the amount and period in words, and the run number to type; the dialog's
 * Post button stays off until the text matches exactly. The request carries an idempotency key
 * made once per dialog, so a double click or a retried request posts once (the server answers
 * the first result with `created: false`). Refusals are shown as the server words them (Payroll
 * lock date, missing GL mapping, already posted).
 *
 * After posting: the result card — status chip, who and when, the journal link, the
 * direct-deposit file panel (N-06-T10: bank selector, summary, create and download), and the
 * links to the payroll register and the pay stubs (N-05-T09) — a link the server marks not
 * available is shown disabled with the deliverable it waits for. Post is off from then on.
 */
import { Button, Dialog } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useId, useRef, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { EftFilePanel } from "../eft/EftFilePanel";
import { formatDay, formatMoney, formatPeriod } from "./format";
import { rm } from "./messages";
import { payRunApi, refusalMessage, type PayRunSummary, type ResultLink } from "./runApi";

interface Props {
  org: string;
  run: PayRunSummary;
  onChange: (run: PayRunSummary) => void;
}

/** Decorative marks (the words beside them carry the meaning). */
const ICON_OK = "\u2713";
const ICON_LOCK = "\u{1F512}";

function newKey(): string {
  const random =
    typeof crypto !== "undefined" && "randomUUID" in crypto
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random()}`;
  return `post-${random}`;
}

export function PostStep({ org, run, onChange }: Readonly<Props>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const id = useId();
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [repeated, setRepeated] = useState(false);
  const key = useRef("");
  const money = (value: string) => formatMoney(locale, value);
  const posted = run.journal !== null;

  const start = () => {
    key.current = newKey();
    setTyped("");
    setError("");
    setOpen(true);
  };

  const confirm = async () => {
    if (busy || typed.trim() !== run.confirmation) return;
    setBusy(true);
    setError("");
    const answer = await payRunApi.post(org, run.id, typed.trim(), key.current);
    setBusy(false);
    if (answer.status === 200) {
      const body = answer.body as PayRunSummary;
      setRepeated(body.created === false);
      setOpen(false);
      onChange(body);
      return;
    }
    setError(refusalMessage(answer.body) || fm(rm.unavailable));
  };

  const linkLabel = (link: ResultLink) => {
    if (link.key === "journal") return fm(rm.linkJournal, { number: run.journal?.number ?? "" });
    if (link.key === "register") return fm(rm.linkRegister);
    if (link.key === "eft") return fm(rm.linkEft);
    return fm(rm.linkStubs);
  };

  const chip =
    run.status === "voided" ? rm.voidedChip : run.status === "paid" ? rm.paidChip : rm.postedChip;

  return (
    <section aria-labelledby={`${id}-title`} className="flex flex-col gap-4">
      <h2 id={`${id}-title`} className="text-lg font-semibold text-fg">
        {fm(rm.postTitle)}
      </h2>
      {posted ? (
        <div
          data-result-card
          className="flex flex-col gap-3 rounded-lg border border-border bg-surface p-4"
        >
          <p className="flex flex-wrap items-center gap-2 text-sm text-fg">
            <span className="rounded-full border border-border px-2 py-0.5 text-xs font-bold text-fg-success">
              <span aria-hidden="true">{ICON_OK}</span> {fm(chip)}
            </span>
            {fm(rm.postedLine, {
              date: run.posted_at ? formatDay(locale, run.posted_at) : "",
              name: run.posted_by ?? fm(rm.someone),
              journal: run.journal?.number ?? "",
              payDate: formatDay(locale, run.pay_date),
            })}
          </p>
          {repeated && (
            <p role="status" className="text-sm text-fg-muted">
              {fm(rm.alreadyPosted)}
            </p>
          )}
          <ul className="flex flex-col gap-2">
            {run.links.map((link) => (
              <li key={link.key} className="flex flex-wrap items-center gap-3 text-sm">
                {link.key === "eft" && link.available ? (
                  <div className="w-full">
                    <EftFilePanel org={org} runId={run.id} canGenerate={Boolean(run.can.eft)} />
                  </div>
                ) : link.available && link.href ? (
                  <Link href={link.href} className="font-semibold text-fg-link underline">
                    {linkLabel(link)}
                  </Link>
                ) : (
                  <span
                    aria-disabled="true"
                    className="rounded-md border border-dashed border-border px-2 py-1 text-fg-disabled"
                  >
                    <span aria-hidden="true">{ICON_LOCK}</span> {linkLabel(link)}
                  </span>
                )}
                {!link.available && link.available_after && (
                  <span className="text-fg-muted">
                    {fm(rm.availableAfter, { deliverable: link.available_after })}
                  </span>
                )}
              </li>
            ))}
          </ul>
          <p className="text-sm text-fg-muted">{fm(rm.postOnce)}</p>
          <div>
            <Button variant="primary" disabled>
              {fm(rm.postButton)}
            </Button>
          </div>
        </div>
      ) : run.status !== "approved" ? (
        <p className="text-sm text-fg-muted">{fm(rm.waitingApproval)}</p>
      ) : (
        <div className="flex flex-col gap-3">
          <p className="text-sm text-fg">
            {fm(rm.postIntro, {
              amount: money(run.totals.approval_amount),
              payDate: formatDay(locale, run.pay_date),
            })}
          </p>
          <div className="flex flex-wrap items-center gap-3">
            <Button
              variant="primary"
              disabled={!run.can.post}
              onClick={start}
              aria-describedby={run.can.post ? undefined : `${id}-perm`}
            >
              {fm(rm.postButton)}
            </Button>
            {!run.can.post && (
              <p id={`${id}-perm`} className="text-sm text-fg-muted">
                {fm(rm.noPostPermission)}
              </p>
            )}
          </div>
        </div>
      )}
      <Dialog
        open={open}
        onOpenChange={(next) => !busy && setOpen(next)}
        title={fm(rm.confirmTitle, { number: run.number })}
        description={fm(rm.confirmSummary, {
          amount: money(run.totals.approval_amount),
          payDate: formatDay(locale, run.pay_date),
          gross: money(run.totals.gross),
          net: money(run.totals.net),
          employer: money(run.totals.employer_contributions),
          period: formatPeriod(locale, run.period_start, run.period_end),
        })}
        closeLabel={fm(rm.close)}
        dismissible={!busy}
        footer={
          <>
            <Button onClick={() => setOpen(false)} disabled={busy}>
              {fm(rm.cancel)}
            </Button>
            <Button
              variant="primary"
              disabled={busy || typed.trim() !== run.confirmation}
              onClick={() => void confirm()}
            >
              {busy
                ? fm(rm.posting)
                : fm(rm.confirmPost, { amount: money(run.totals.approval_amount) })}
            </Button>
          </>
        }
      >
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void confirm();
          }}
          className="flex flex-col gap-2"
        >
          <label htmlFor={`${id}-confirm`} className="text-sm font-medium text-fg">
            {fm(rm.confirmLabel, { number: run.confirmation })}
          </label>
          <input
            id={`${id}-confirm`}
            value={typed}
            autoComplete="off"
            aria-describedby={`${id}-hint`}
            onChange={(event) => setTyped(event.target.value)}
            className="min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg"
          />
          <p id={`${id}-hint`} className="text-xs text-fg-muted">
            {fm(rm.confirmHint)}
          </p>
          {error && (
            <p role="alert" className="text-sm font-medium text-fg-danger">
              {error}
            </p>
          )}
        </form>
      </Dialog>
    </section>
  );
}
