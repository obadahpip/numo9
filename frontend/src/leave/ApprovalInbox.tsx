"use client";

/**
 * Leave approval inbox (M-03-T13, wireframe m03-323), `/o/:org/people/leave/approvals`, from
 * `GET …/leave/inbox`:
 *
 * - tabs **Waiting for me** (sent to me as manager, or to HR), **All pending** (HR only: every
 *   request HR may decide) and **Decided** (what I approved or rejected), with counts;
 * - one row per request: employee, type (icon + name), dates, working days, balance after, flags
 *   (overlap with colleagues of the same department, negative balance within the policy,
 *   statutory holidays not counted — flagged, never blocked) and when it was submitted;
 * - select rows (checkboxes, select all) and **approve them all in one action** (`POST
 *   …/leave/requests/decisions`: each request is decided on its own, refusals are listed) or
 *   **reject** them with a reason (required, sent to each employee in their language);
 * - keyboard: ↑ ↓ move between rows, Space selects, Shift+↓ extends the selection, A approves the
 *   selection, R opens the reject dialog;
 * - the person's own requests never appear (no self-approval: they go to HR).
 */
import { Button, Dialog } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import {
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
  type KeyboardEvent,
  type ReactNode,
} from "react";

import { useFormatMessage } from "@/i18n";

import {
  errorText,
  leaveApi,
  type BulkAnswer,
  type InboxAnswer,
  type InboxRow,
  type InboxTab,
} from "./api";
import { TYPE_ICON } from "./calendarModel";
import { shortDate } from "./dates";
import { lim, lm } from "./messages";

interface Outcome {
  decision: "approve" | "reject";
  count: number;
  failed: { name: string; detail: string }[];
}

export function ApprovalInbox({ org }: { org: string }) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const ids = { reason: useId(), heading: useId() };
  const [tab, setTab] = useState<InboxTab>("waiting");
  const [answer, setAnswer] = useState<InboxAnswer | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [attempt, setAttempt] = useState(0);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [focusRow, setFocusRow] = useState(0);
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");
  const [reasonError, setReasonError] = useState("");
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const [failure, setFailure] = useState("");
  const rowRefs = useRef<(HTMLTableRowElement | null)[]>([]);
  const keyboard = useRef(false);

  useEffect(() => {
    let cancelled = false;
    setState("loading");
    void leaveApi.inbox(org, tab).then((r) => {
      if (cancelled) return;
      if (r.status === 200) {
        setAnswer(r.body);
        setTab(r.body.tab);
        setState("ready");
      } else setState("error");
    });
    return () => {
      cancelled = true;
    };
  }, [org, tab, attempt]);

  const rows = answer?.results ?? [];
  const deciding = tab !== "decided";
  const chosen = rows.filter((r) => selected.has(r.id));

  useEffect(() => {
    if (keyboard.current) rowRefs.current[focusRow]?.focus();
  }, [focusRow]);

  const toggle = useCallback((id: string, on?: boolean) => {
    setSelected((current) => {
      const next = new Set(current);
      const want = on ?? !next.has(id);
      if (want) next.add(id);
      else next.delete(id);
      return next;
    });
  }, []);

  const decide = async (decision: "approve" | "reject", text = "") => {
    if (!chosen.length || busy) return;
    setBusy(true);
    setFailure("");
    const result = await leaveApi.decideMany(
      org,
      chosen.map((r) => r.id),
      decision,
      text,
    );
    setBusy(false);
    if (result.status !== 200) {
      const message =
        errorText(result.body, "reason") || errorText(result.body) || String(result.status);
      if (decision === "reject") setReasonError(message);
      else setFailure(message);
      return;
    }
    const body = result.body as BulkAnswer;
    const names = new Map(rows.map((r) => [r.id, r.worker.name]));
    setOutcome({
      decision,
      count: body.decided.length,
      failed: body.failed.map((f) => ({ name: names.get(f.id) ?? f.id, detail: f.detail })),
    });
    setSelected(new Set(body.failed.map((f) => f.id)));
    setRejecting(false);
    setReason("");
    setAttempt((n) => n + 1);
  };

  const confirmReject = () => {
    if (!reason.trim()) {
      setReasonError(fm(lim.reasonRequired));
      return;
    }
    void decide("reject", reason.trim());
  };

  const onRowsKey = (event: KeyboardEvent<HTMLTableSectionElement>) => {
    if (
      (event.target as HTMLElement).tagName === "INPUT" &&
      event.key !== "ArrowDown" &&
      event.key !== "ArrowUp"
    )
      return;
    const row = rows[focusRow];
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const next = Math.max(
        0,
        Math.min(rows.length - 1, focusRow + (event.key === "ArrowDown" ? 1 : -1)),
      );
      if (event.shiftKey && deciding) {
        if (row) toggle(row.id, true);
        const target = rows[next];
        if (target) toggle(target.id, true);
      }
      keyboard.current = true;
      setFocusRow(next);
    } else if (event.key === " " && row && deciding) {
      event.preventDefault();
      toggle(row.id);
    } else if ((event.key === "a" || event.key === "A") && deciding && chosen.length) {
      event.preventDefault();
      void decide("approve");
    } else if ((event.key === "r" || event.key === "R") && deciding && chosen.length) {
      event.preventDefault();
      setReasonError("");
      setRejecting(true);
    }
  };

  const range = (r: InboxRow) =>
    fm(lim.range, {
      start: shortDate(r.start_date, locale),
      end: shortDate(r.end_date, locale),
      same: r.start_date === r.end_date ? "yes" : "no",
    });

  const flags = (r: InboxRow): ReactNode[] => {
    const out: ReactNode[] = [];
    if (r.flags.overlap.length)
      out.push(
        fm(lim.overlap, {
          names: r.flags.overlap.join(", "),
          department: r.flags.department?.name ?? "none",
        }),
      );
    if (r.flags.negative)
      out.push(
        r.flags.negative.verdict === "fix"
          ? fm(lim.beyond)
          : fm(lim.negative, { limit: r.flags.negative.limit ?? "none" }),
      );
    for (const h of r.flags.holidays)
      out.push(
        fm(lim.holidayFlag, {
          name: (locale.startsWith("fr") && h.name_fr) || h.name,
          date: shortDate(h.date, locale),
        }),
      );
    return out;
  };

  const days = (value: string | null) =>
    value === null
      ? fm(lim.noBalance)
      : fm(lm.days, { days: value, count: Math.abs(Number(value)) });

  const tabs: InboxTab[] = answer?.is_hr ? ["waiting", "all", "decided"] : ["waiting", "decided"];
  const allChosen = rows.length > 0 && chosen.length === rows.length;

  let body: ReactNode;
  if (state === "loading" && !answer) body = <p role="status">{fm(lim.loading)}</p>;
  else if (state === "error")
    body = (
      <div role="alert" className="flex flex-col gap-2">
        <p>{fm(lim.failed)}</p>
        <div>
          <Button size="sm" onClick={() => setAttempt((n) => n + 1)}>
            {fm(lim.retry)}
          </Button>
        </div>
      </div>
    );
  else if (!rows.length) body = <p className="text-sm text-fg-muted">{fm(lim.empty, { tab })}</p>;
  else
    body = (
      <div className="relative overflow-x-auto" data-table-scroll="">
        <table className="w-full border-collapse text-sm" aria-label={fm(lim.grid)} data-inbox="">
          <thead>
            <tr className="border-b border-border-strong text-start">
              {deciding ? (
                <th scope="col" className="w-10 p-2">
                  <input
                    type="checkbox"
                    aria-label={fm(lim.selectAll)}
                    checked={allChosen}
                    onChange={(event) =>
                      setSelected(event.target.checked ? new Set(rows.map((r) => r.id)) : new Set())
                    }
                    className="h-5 w-5"
                  />
                </th>
              ) : null}
              {[
                lim.employee,
                lim.type,
                lim.dates,
                lim.workingDays,
                lim.balanceAfter,
                lim.flags,
              ].map((label) => (
                <th key={label.id} scope="col" className="p-2 text-start font-medium">
                  {fm(label)}
                </th>
              ))}
              <th scope="col" className="p-2 text-start font-medium">
                {fm(deciding ? lim.submitted : lim.decision)}
              </th>
            </tr>
          </thead>
          <tbody onKeyDown={onRowsKey}>
            {rows.map((r, n) => {
              const isChosen = selected.has(r.id);
              const negative = r.flags.after !== null && Number(r.flags.after) < 0;
              return (
                <tr
                  key={r.id}
                  ref={(node) => {
                    rowRefs.current[n] = node;
                  }}
                  tabIndex={n === focusRow ? 0 : -1}
                  aria-selected={deciding ? isChosen : undefined}
                  onFocus={() => setFocusRow(n)}
                  data-request={r.id}
                  className={`border-b border-border outline-offset-[-2px] ${isChosen ? "bg-surface-accent-subtle" : ""}`}
                >
                  {deciding ? (
                    <td className="p-2">
                      <input
                        type="checkbox"
                        tabIndex={-1}
                        aria-label={fm(lim.selectRow, { name: r.worker.name, dates: range(r) })}
                        checked={isChosen}
                        onChange={() => toggle(r.id)}
                        className="h-5 w-5"
                      />
                    </td>
                  ) : null}
                  <td className="p-2 font-medium">{r.worker.name}</td>
                  <td className="p-2">
                    <span aria-hidden="true">{TYPE_ICON[r.policy.leave_type]} </span>
                    {fm(lm.type, { type: r.policy.leave_type })}
                  </td>
                  <td className="p-2">{range(r)}</td>
                  <td className="p-2">{r.days}</td>
                  <td className={`p-2 ${negative ? "font-semibold text-fg-danger" : ""}`}>
                    {days(r.flags.after)}
                  </td>
                  <td className="p-2 text-fg-warning" data-flags="">
                    {flags(r).map((text, k) => (
                      <span key={k} className="block">
                        <span aria-hidden="true">{GLYPH.warning}</span>
                        {text}
                      </span>
                    ))}
                  </td>
                  <td className="p-2">
                    {deciding
                      ? r.submitted_at
                        ? shortDate(r.submitted_at.slice(0, 10), locale)
                        : ""
                      : fm(lim.decided, {
                          status: fm(lm.status, { status: r.status }),
                          reason: r.decision_reason || "none",
                        })}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    );

  const names = chosen.slice(0, 3).map((r) => r.worker.name);

  return (
    <div className="flex flex-col gap-4" data-approval-inbox="">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 id={ids.heading} className="text-2xl font-semibold tracking-tight text-fg">
          {fm(lim.title)}
        </h1>
        <Link href={`/o/${org}/people/leave`} className="text-sm text-fg underline">
          {fm(lim.calendarLink)}
        </Link>
      </div>
      <div role="tablist" aria-label={fm(lim.tabs)} className="flex gap-6 border-b border-border">
        {tabs.map((key) => (
          <button
            key={key}
            type="button"
            role="tab"
            aria-selected={tab === key}
            onClick={() => {
              setTab(key);
              setSelected(new Set());
              setFocusRow(0);
              setOutcome(null);
            }}
            className={`min-h-11 px-1 text-sm ${
              tab === key ? "border-b-2 border-fg font-semibold text-fg" : "text-fg-muted"
            }`}
          >
            {fm(lim.tab, {
              tab: key,
              count: key === "decided" || !answer ? "none" : String(answer.counts[key]),
            })}
          </button>
        ))}
      </div>
      <div role="status" aria-live="polite" className="text-sm" data-outcome="">
        {busy ? fm(lim.working) : null}
        {outcome && !busy ? (
          <>
            <p className="font-semibold">
              {fm(lim.done, { decision: outcome.decision, count: outcome.count })}
            </p>
            {outcome.failed.length ? (
              <>
                <p>{fm(lim.someFailed, { count: outcome.failed.length })}</p>
                <ul className="list-disc ps-5">
                  {outcome.failed.map((f) => (
                    <li key={f.name + f.detail}>{fm(lim.failedItem, f)}</li>
                  ))}
                </ul>
              </>
            ) : null}
          </>
        ) : null}
      </div>
      {failure ? (
        <p role="alert" className="text-sm text-fg-danger">
          {fm(lim.decideFailed, { reason: failure })}
        </p>
      ) : null}
      {deciding && chosen.length ? (
        <div
          className="flex flex-wrap items-center justify-between gap-3 rounded-md bg-surface-inverse px-4 py-3 text-fg-inverse"
          data-bulk-bar=""
        >
          <span className="font-semibold">{fm(lim.selected, { count: chosen.length })}</span>
          <div className="flex gap-2">
            <Button
              variant="primary"
              onClick={() => void decide("approve")}
              disabled={busy}
              aria-keyshortcuts="A"
            >
              {fm(lim.approve, { count: chosen.length })}
            </Button>
            <Button
              variant="secondary"
              onClick={() => {
                setReasonError("");
                setRejecting(true);
              }}
              disabled={busy}
              aria-keyshortcuts="R"
            >
              {fm(lim.reject)}
            </Button>
          </div>
        </div>
      ) : null}
      {body}
      <p className="rounded-md border border-border bg-surface-subtle p-3 text-sm">
        {fm(lim.ownNote)}
      </p>
      <p className="text-xs text-fg-muted">{fm(lim.approveNote)}</p>
      <p className="text-xs text-fg-muted">{fm(lim.keyboard)}</p>
      <Dialog
        open={rejecting}
        onOpenChange={setRejecting}
        title={fm(lim.rejectTitle, { count: chosen.length })}
        description={fm(lim.rejectWho, {
          names: names.join(", "),
          more: Math.max(0, chosen.length - names.length),
        })}
        closeLabel={fm(lim.close)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setRejecting(false)}>
              {fm(lim.cancel)}
            </Button>
            <Button variant="primary" onClick={confirmReject} disabled={busy}>
              {fm(lim.confirmReject)}
            </Button>
          </>
        }
      >
        <div className="flex flex-col gap-2">
          <label htmlFor={ids.reason} className="grid gap-1 font-medium">
            {fm(lim.reason)}
            <input
              id={ids.reason}
              value={reason}
              maxLength={500}
              aria-invalid={reasonError ? true : undefined}
              aria-describedby={reasonError ? `${ids.reason}-error` : undefined}
              onChange={(event) => {
                setReason(event.target.value);
                setReasonError("");
              }}
              className="min-h-11 rounded-md border border-border-strong bg-surface px-3 font-normal"
            />
          </label>
          {reasonError ? (
            <p id={`${ids.reason}-error`} className="text-fg-danger">
              {reasonError}
            </p>
          ) : null}
          <p className="text-fg-muted">{fm(lim.notified)}</p>
        </div>
      </Dialog>
    </div>
  );
}

/** Decorative glyph (aria-hidden: the flag says it in words). */
const GLYPH = { warning: "⚠ " } as const;
