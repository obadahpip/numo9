"use client";

/**
 * Wizard step 4 — Approve (N-02-T18, wireframe n02-443): the limit indicator (a bar and a
 * sentence: "Within your limit…" or "You can approve pay runs up to 20,000.00. This run
 * (24,850.12) will be sent to Omar Haddad for approval."), then the action:
 *
 * - within the limit → **Approve run**;
 * - over it → **Send to …**: the server routes the run to the next approvers (notified) and
 *   answers 403 `approval.limit_exceeded` with them, shown as "Sent to … for approval";
 * - the preparer (creator or submitter) → the button is off with the reason (preparer ≠
 *   approver); without the permission → off with the reason.
 *
 * The server enforces every rule whatever this screen shows. The approval history lists each
 * step (submitted, sent on, approved, sent back) with who and when.
 */
import { Button } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { formatDay, formatMoney } from "./format";
import { rm } from "./messages";
import { payRunApi, refusalMessage, type PayRunSummary, type RunRefusal } from "./runApi";

interface Props {
  org: string;
  run: PayRunSummary;
  onChange: (run: PayRunSummary) => void;
}

/** Decorative marks next to the limit sentence (the sentence says it in words). */
const ICON_OK = "\u2713";
const ICON_OVER = "\u2715";

function names(approvers: { name: string }[]): string {
  return approvers.map((a) => a.name).join(", ");
}

export function ApproveStep({ org, run, onChange }: Readonly<Props>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const id = useId();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ tone: "ok" | "error"; text: string } | null>(null);
  const money = (value: string) => formatMoney(locale, value);
  const { approval } = run;
  const amount = money(approval.amount);
  const nextNames = names(approval.next_approvers);
  const submitted = [...run.history].reverse().find((s) => s.action === "submitted");

  let sentence: string;
  if (approval.limit === null) {
    sentence = fm(rm.noLimit, { names: nextNames, amount });
  } else if (approval.within_limit) {
    sentence = fm(rm.withinLimit, { limit: money(approval.limit), amount });
  } else if (nextNames) {
    sentence = fm(rm.overLimit, { limit: money(approval.limit), amount, names: nextNames });
  } else {
    sentence = fm(rm.overLimitNobody, { limit: money(approval.limit), amount });
  }
  const ratio =
    approval.limit === null || Number(approval.limit) === 0
      ? 1
      : Math.min(1, Number(approval.amount) / Number(approval.limit));
  const blocked = approval.is_preparer
    ? fm(rm.preparerBlocked)
    : run.can.approve
      ? ""
      : fm(rm.noPermission);
  const routes = !approval.within_limit;

  const act = async () => {
    setBusy(true);
    setNotice(null);
    const answer = await payRunApi.approve(org, run.id);
    setBusy(false);
    if (answer.status === 200) {
      setNotice({ tone: "ok", text: fm(rm.approved) });
      onChange(answer.body as PayRunSummary);
      return;
    }
    const refusal = answer.body as RunRefusal;
    if (refusal.routed && refusal.approvers?.length) {
      setNotice({ tone: "ok", text: fm(rm.routed, { names: names(refusal.approvers) }) });
      const fresh = await payRunApi.get(org, run.id);
      if (fresh.status === 200) onChange(fresh.body);
      return;
    }
    setNotice({ tone: "error", text: refusalMessage(refusal) || fm(rm.unavailable) });
  };

  return (
    <section aria-labelledby={`${id}-title`} className="flex flex-col gap-4">
      <h2 id={`${id}-title`} className="text-lg font-semibold text-fg">
        {fm(rm.approveTitle)}
      </h2>
      {submitted?.by && (
        <p className="text-sm text-fg-muted">{fm(rm.submittedBy, { name: submitted.by })}</p>
      )}
      <div className="flex flex-col gap-2 rounded-lg border border-border bg-surface p-4">
        <div
          role="meter"
          aria-label={fm(rm.limitBarLabel)}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.round(ratio * 100)}
          aria-valuetext={sentence}
          className="h-3 w-full overflow-hidden rounded-full border border-border bg-surface-muted"
        >
          <div
            className={approval.within_limit ? "h-full bg-fg-success" : "h-full bg-fg-danger"}
            style={{ width: `${Math.round(ratio * 100)}%` }}
          />
        </div>
        <p
          data-limit-sentence
          className={`text-sm font-medium ${approval.within_limit ? "text-fg-success" : "text-fg-danger"}`}
        >
          <span aria-hidden="true">{approval.within_limit ? ICON_OK : ICON_OVER}</span> {sentence}
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <Button
          variant="primary"
          disabled={busy || Boolean(blocked) || (routes && !nextNames)}
          onClick={() => void act()}
          aria-describedby={blocked ? `${id}-blocked` : undefined}
        >
          {routes && nextNames ? fm(rm.sendTo, { names: nextNames }) : fm(rm.approve)}
        </Button>
        {blocked && (
          <p id={`${id}-blocked`} className="text-sm text-fg-muted">
            {blocked}
          </p>
        )}
      </div>
      {notice && (
        <p
          role={notice.tone === "error" ? "alert" : "status"}
          className={`text-sm font-medium ${notice.tone === "error" ? "text-fg-danger" : "text-fg"}`}
        >
          {notice.text}
        </p>
      )}
      {run.history.length > 0 && (
        <div>
          <h3 className="mb-2 text-sm font-semibold text-fg">{fm(rm.history)}</h3>
          <ol className="flex flex-col gap-1 text-sm text-fg-muted">
            {run.history.map((step) => (
              <li key={`${step.action}-${step.at}`}>
                {fm(step.reason ? rm.historyRowReason : rm.historyRow, {
                  action: step.label,
                  name: step.by ?? fm(rm.someone),
                  date: formatDay(locale, step.at),
                  reason: step.reason,
                })}
              </li>
            ))}
          </ol>
        </div>
      )}
    </section>
  );
}
