"use client";

/**
 * Time approval inbox (J-02-T10), `/o/:org/projects/time-approvals` (`?user=&week=` from the
 * approvals inbox item): submitted time of the organisation, 50 a page, filtered by status chips
 * (Waiting — the default —, Approved, Rejected, with counts) and a search on person, project and
 * notes. **Bulk approve**: tick the rows (or the whole page) and Approve N sends them all in one
 * action. Reject asks one reason for the selection; each row also has its own Reject with a
 * required reason (shown to the person on their timesheet). Approved rows can be unapproved (so the
 * person can edit them). The approver's own time is listed but never selectable: someone else
 * approves it (approver ≠ submitter — the API refuses it too). Approving again changes nothing:
 * approved time is recorded once.
 */
import {
  Badge,
  Button,
  Checkbox,
  Dialog,
  EmptyState,
  ErrorState,
  Input,
  type FeatureDecision,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { GatedPanel, decisionFromError } from "@/catalogue/Gated";
import { useFormatMessage } from "@/i18n";

import { refusalMessage, timeApi, type EntryPage, type EntryStatus, type Outcome } from "./api";
import { formatMinutes } from "./duration";
import { approvalMessages as am, tm, timerMessages } from "./messages";
import { addDays, dateOf } from "./week";
import { bm } from "./billable/messages";

const CHIPS: { status: EntryStatus; label: typeof am.waiting }[] = [
  { status: "submitted", label: am.waiting },
  { status: "approved", label: am.approvedChip },
  { status: "rejected", label: am.rejectedChip },
  // J-03-T08: billed time, each entry linking to its invoice.
  { status: "billed", label: bm.billedChip },
];

export function ApprovalInbox({ org, user, week }: { org: string; user?: string; week?: string }) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const [status, setStatus] = useState<EntryStatus>("submitted");
  const [search, setSearch] = useState("");
  const [pageNo, setPageNo] = useState(1);
  const [page, setPage] = useState<EntryPage | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [gated, setGated] = useState<FeatureDecision | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [rejecting, setRejecting] = useState<string | null>(null);
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [bulkReject, setBulkReject] = useState(false);
  const [bulkReason, setBulkReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const result = await timeApi.list(org, {
      status,
      q: search.trim() || undefined,
      user,
      from: week,
      to: week ? addDays(week, 6) : undefined,
      page: pageNo,
      page_size: 50,
    });
    const decision = result.status === 402 ? decisionFromError(result.body) : null;
    if (decision) {
      setGated(decision);
      setState("ready");
    } else if (result.status === 200 && Array.isArray(result.body?.results)) {
      setPage(result.body);
      setState("ready");
    } else {
      setState("error");
    }
  }, [org, status, search, user, week, pageNo]);

  useEffect(() => {
    const timer = setTimeout(() => void load(), 200);
    return () => clearTimeout(timer);
  }, [load, attempt]);

  useEffect(() => setSelected(new Set()), [status, search, pageNo]);

  if (gated) return <GatedPanel decision={gated} />;

  const rows = page?.results ?? [];
  const selectable = rows.filter((e) =>
    status === "approved" ? e.blocked !== "self" : e.can_approve,
  );
  const chosen = rows.filter((e) => selected.has(e.id));
  const chosenMinutes = chosen.reduce((n, e) => n + (e.minutes ?? 0), 0);
  const allChosen = selectable.length > 0 && selectable.every((e) => selected.has(e.id));
  const day = (iso: string) =>
    new Intl.DateTimeFormat(locale, { weekday: "short", month: "short", day: "numeric" }).format(
      dateOf(iso),
    );

  const report = (result: { status: number; body: Outcome }, action: string) => {
    const body = result.body;
    const parts: string[] = [];
    const count = body.entries?.length ?? 0;
    if (count) parts.push(fm(am.done, { count, action }));
    if (body.skipped?.length) {
      parts.push(fm(am.skipped, { count: body.skipped.length, reason: body.skipped[0]!.detail }));
    }
    if (!parts.length) parts.push(refusalMessage(body) ?? "");
    setNotice(parts.join(" "));
  };

  const act = async (
    action: "approved" | "rejected" | "unapproved",
    ids: string[],
    reason?: { reason?: string; reasons?: Record<string, string> },
  ) => {
    if (!ids.length) return;
    setBusy(true);
    setError(null);
    const result =
      action === "approved"
        ? await timeApi.approve(org, ids)
        : action === "unapproved"
          ? await timeApi.unapprove(org, ids)
          : await timeApi.reject(org, { ids, ...reason });
    setBusy(false);
    report(result, action);
    setSelected(new Set());
    setRejecting(null);
    setBulkReject(false);
    setBulkReason("");
    setAttempt((n) => n + 1);
  };

  const toggle = (id: string, on: boolean) =>
    setSelected((all) => {
      const next = new Set(all);
      if (on) next.add(id);
      else next.delete(id);
      return next;
    });

  return (
    <section className="flex flex-col gap-4" aria-labelledby="time-approvals-title">
      <h1 id="time-approvals-title" className="text-2xl font-semibold tracking-tight text-fg">
        {fm(am.title)}
      </h1>
      <div className="flex flex-wrap items-center gap-3">
        <div role="group" aria-label={fm(am.statuses)} className="flex gap-1">
          {CHIPS.map((chip) => (
            <Button
              key={chip.status}
              size="sm"
              variant={status === chip.status ? "primary" : "secondary"}
              aria-pressed={status === chip.status}
              onClick={() => {
                setStatus(chip.status);
                setPageNo(1);
              }}
            >
              {fm(chip.label, { count: page?.counts[chip.status] ?? 0 })}
            </Button>
          ))}
        </div>
        <Input
          type="search"
          aria-label={fm(am.search)}
          placeholder={fm(am.search)}
          className="max-w-xs"
          value={search}
          onChange={(event) => {
            setSearch(event.target.value);
            setPageNo(1);
          }}
        />
      </div>

      <p role="status" className="text-sm">
        {notice}
      </p>

      {chosen.length > 0 ? (
        <div
          role="region"
          aria-label={fm(am.selected, {
            count: chosen.length,
            hours: formatMinutes(chosenMinutes),
          })}
          className="flex flex-wrap items-center justify-between gap-3 rounded-md bg-surface-inverse p-3 text-fg-inverse"
        >
          <span className="font-semibold">
            {fm(am.selected, { count: chosen.length, hours: formatMinutes(chosenMinutes) })}
          </span>
          <div className="flex gap-2">
            {status === "approved" ? (
              <Button
                disabled={busy}
                onClick={() =>
                  void act(
                    "unapproved",
                    chosen.map((e) => e.id),
                  )
                }
              >
                {fm(am.unapprove)}
              </Button>
            ) : (
              <>
                <Button
                  variant="primary"
                  disabled={busy}
                  onClick={() =>
                    void act(
                      "approved",
                      chosen.map((e) => e.id),
                    )
                  }
                >
                  {fm(am.approveSelected, { count: chosen.length })}
                </Button>
                <Button disabled={busy} onClick={() => setBulkReject(true)}>
                  {fm(am.rejectSelected)}
                </Button>
              </>
            )}
          </div>
        </div>
      ) : null}

      {state === "error" ? (
        <ErrorState
          title={fm(am.failed)}
          retryLabel={fm(tm.retry)}
          onRetry={() => setAttempt((n) => n + 1)}
        />
      ) : state === "loading" ? null : rows.length === 0 ? (
        <EmptyState title={fm(am.empty)} body={fm(am.emptyBody)} />
      ) : (
        <div className="overflow-x-auto rounded-md border">
          <table className="w-full border-collapse text-sm">
            <thead className="bg-surface-subtle">
              <tr>
                <th scope="col" className="p-2">
                  <Checkbox
                    aria-label={fm(am.selectAll)}
                    disabled={
                      selectable.length === 0 || status === "rejected" || status === "billed"
                    }
                    checked={allChosen}
                    onCheckedChange={(checked) =>
                      setSelected(new Set(checked === true ? selectable.map((e) => e.id) : []))
                    }
                  />
                </th>
                <th scope="col" className="p-2 text-start">
                  {fm(am.person)}
                </th>
                <th scope="col" className="p-2 text-start">
                  {fm(am.date)}
                </th>
                <th scope="col" className="p-2 text-start">
                  {fm(tm.projectTask)}
                </th>
                <th scope="col" className="p-2 text-start">
                  {fm(am.notes)}
                </th>
                <th scope="col" className="p-2 text-start">
                  {fm(tm.billable)}
                </th>
                <th scope="col" className="p-2 text-end">
                  {fm(am.hours)}
                </th>
                <th scope="col" className="p-2 text-end">
                  {fm(am.rate)}
                </th>
                <th scope="col" className="p-2 text-start">
                  {fm(am.actions)}
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((entry) => {
                const own = entry.blocked === "self";
                const project = fm(tm.projectLabel, {
                  code: entry.project.code,
                  name: entry.task?.name ?? fm(tm.noTask),
                });
                return (
                  <tr key={entry.id} className="border-t align-top">
                    <td className="p-2">
                      {own || status === "rejected" || status === "billed" ? null : (
                        <Checkbox
                          aria-label={fm(am.selectRow, {
                            person: entry.user.name,
                            date: day(entry.date),
                            project,
                          })}
                          checked={selected.has(entry.id)}
                          onCheckedChange={(checked) => toggle(entry.id, checked === true)}
                        />
                      )}
                    </td>
                    <td className="p-2">{entry.user.name}</td>
                    <td className="p-2">{day(entry.date)}</td>
                    <td className="p-2">{project}</td>
                    <td className="p-2">{entry.notes}</td>
                    <td className="p-2">{fm(entry.billable ? tm.yes : tm.no)}</td>
                    <td className="p-2 text-end tabular-nums">
                      {formatMinutes(entry.minutes ?? 0)}
                    </td>
                    <td className="p-2 text-end tabular-nums">{entry.rate ?? ""}</td>
                    <td className="p-2">
                      {own ? (
                        <span className="text-fg-subtle">{fm(am.own)}</span>
                      ) : status === "submitted" && entry.can_approve ? (
                        <div className="flex flex-col gap-2">
                          <div className="flex gap-2">
                            <Button
                              size="sm"
                              disabled={busy}
                              onClick={() => void act("approved", [entry.id])}
                            >
                              {fm(am.approve)}
                            </Button>
                            <Button size="sm" onClick={() => setRejecting(entry.id)}>
                              {fm(am.reject)}
                            </Button>
                          </div>
                          {rejecting === entry.id ? (
                            <div className="flex flex-wrap items-center gap-2">
                              <Input
                                aria-label={fm(am.reason)}
                                placeholder={fm(am.reason)}
                                value={reasons[entry.id] ?? ""}
                                onChange={(event) =>
                                  setReasons((all) => ({ ...all, [entry.id]: event.target.value }))
                                }
                              />
                              <Button
                                size="sm"
                                disabled={busy}
                                onClick={() => {
                                  const reason = (reasons[entry.id] ?? "").trim();
                                  if (!reason) setError(fm(am.reasonRequired));
                                  else
                                    void act("rejected", [entry.id], {
                                      reasons: { [entry.id]: reason },
                                    });
                                }}
                              >
                                {fm(am.rejectEntry)}
                              </Button>
                            </div>
                          ) : null}
                        </div>
                      ) : status === "approved" ? (
                        <Button
                          size="sm"
                          disabled={busy}
                          onClick={() => void act("unapproved", [entry.id])}
                        >
                          {fm(am.unapprove)}
                        </Button>
                      ) : entry.status === "billed" ? (
                        <span className="flex flex-wrap items-center gap-2" data-billed-entry="">
                          <Badge tone="success">{fm(bm.billed)}</Badge>
                          {entry.billed_on ? (
                            <Link href={entry.billed_on.url} className="text-fg-link underline">
                              {fm(bm.billedOn, { invoice: entry.billed_on.number })}
                            </Link>
                          ) : null}
                        </span>
                      ) : (
                        <span className="text-fg-subtle">{entry.rejection_reason}</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {error && !bulkReject ? <p className="text-sm text-fg-danger">{error}</p> : null}

      {page && page.count > rows.length ? (
        <div className="flex items-center gap-3 text-sm">
          <span>{fm(am.showing, { shown: rows.length, count: page.count })}</span>
          {page.page < page.pages ? (
            <Button size="sm" onClick={() => setPageNo((n) => n + 1)}>
              {fm(am.more)}
            </Button>
          ) : null}
        </div>
      ) : null}

      <Dialog
        open={bulkReject}
        onOpenChange={setBulkReject}
        title={fm(am.rejectTitle, { count: chosen.length })}
        closeLabel={fm(timerMessages.close)}
        footer={
          <Button
            variant="primary"
            disabled={busy}
            onClick={() => {
              if (!bulkReason.trim()) setError(fm(am.reasonRequired));
              else
                void act(
                  "rejected",
                  chosen.map((e) => e.id),
                  { reason: bulkReason.trim() },
                );
            }}
          >
            {fm(am.reject)}
          </Button>
        }
      >
        <label className="flex flex-col gap-1 text-sm">
          {fm(am.reason)}
          <Input value={bulkReason} onChange={(event) => setBulkReason(event.target.value)} />
        </label>
        {error ? <p className="mt-2 text-sm text-fg-danger">{error}</p> : null}
      </Dialog>
    </section>
  );
}
