"use client";

/**
 * Self-service leave (M-06-T09, wireframe m06-501 frame 1), `/o/:org/me/leave`: your balance
 * cards (available days, balance, pending), **Request time off** — the M-03 request modal reused
 * with the self-service source (`/me/leave/policies|preview|requests`: your own leave types, the
 * live balance preview with statutory holidays not counted and the Review / Fix verdicts, the
 * request submitted at once to your manager or HR) — and your requests with status chips (icon +
 * word) and the approver's reason; a submitted or approved request can be cancelled.
 */
import { Badge, Button, EmptyState, ErrorState, formatDate, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useMemo, useState } from "react";

import { useFormatMessage } from "@/i18n";
import type { LeaveRequest, RequestStatus } from "@/leave/api";
import { lm } from "@/leave/messages";
import { RequestModal, type RequestSource } from "@/leave/RequestModal";

import { meApi, type Me, type MeLeave } from "./api";
import { slm } from "./leaveMessages";
import { snm } from "./messages";
import { SelfServiceFrame } from "./SelfServiceFrame";

const STATUS_ICON: Record<RequestStatus, string> = {
  draft: "✎",
  submitted: "◷",
  approved: "✓",
  rejected: "✕",
  cancelled: "–",
};
const STATUS_TONE = {
  draft: "neutral",
  submitted: "warning",
  approved: "success",
  rejected: "danger",
  cancelled: "neutral",
} as const;

export function MyLeave({ org, me }: Readonly<{ org: string; me: Me }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [data, setData] = useState<MeLeave | null>(null);
  const [failed, setFailed] = useState(false);
  const [open, setOpen] = useState(false);
  const [notice, setNotice] = useState("");
  const [tick, setTick] = useState(0);
  const date = (iso: string) => formatDate(iso, { locale, timeZone: "America/Toronto" });

  useEffect(() => {
    let live = true;
    void meApi.leave(org).then((r) => {
      if (!live) return;
      if (r.status === 200) {
        setData(r.body);
        setFailed(false);
      } else setFailed(true);
    });
    return () => {
      live = false;
    };
  }, [org, tick]);

  const source = useMemo<RequestSource>(
    () => ({
      policies: async () => {
        const r = await meApi.leave(org);
        return r.status === 200 ? r.body.policies : [];
      },
      preview: (query) =>
        meApi.previewLeave(org, {
          policy: query.policy,
          start_date: query.start_date,
          end_date: query.end_date,
          starts_afternoon: query.starts_afternoon,
          ends_morning: query.ends_morning,
          hours: query.hours,
          exclude: query.exclude,
        }),
      create: (body) =>
        meApi.createLeave(org, {
          policy: body.policy,
          start_date: body.start_date,
          end_date: body.end_date,
          starts_afternoon: Boolean(body.starts_afternoon),
          ends_morning: Boolean(body.ends_morning),
          hours: body.hours ?? null,
          note: body.note ?? "",
          submit: true,
        }),
    }),
    [org],
  );

  const reload = useCallback(() => setTick((n) => n + 1), []);
  const cancel = async (request: LeaveRequest) => {
    const r = await meApi.cancelLeave(org, request.id);
    if (r.status === 200) {
      setNotice(
        fm(slm.cancelled, {
          dates: fm(slm.dates, { start: date(request.start_date), end: date(request.end_date) }),
        }),
      );
      reload();
    }
  };

  if (failed)
    return <ErrorState title={fm(slm.failed)} retryLabel={fm(snm.retry)} onRetry={reload} />;
  return (
    <div data-me-leave="">
      <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(slm.title)}</h1>
      <p role="status" aria-live="polite" className="min-h-5 text-sm">
        {notice}
      </p>
      {data === null ? null : (
        <>
          <section aria-label={fm(slm.balances)} className="mt-2 grid gap-3 sm:grid-cols-2">
            {data.balances.length === 0 ? (
              <EmptyState title={fm(slm.noPolicy)} compact />
            ) : (
              data.balances.map((row) => (
                <div
                  key={row.policy.id}
                  className="rounded-xl border border-border bg-surface p-4"
                  data-balance={row.policy.leave_type}
                >
                  <h2 className="text-sm font-semibold text-fg-muted">{row.policy.name}</h2>
                  <p className="mt-2 text-2xl font-extrabold">
                    {fm(slm.available, { days: Number(row.available) })}
                  </p>
                  <p className="mt-1 text-xs text-fg-muted">
                    {fm(slm.balanceLine, { balance: row.days, pending: row.pending })}
                  </p>
                </div>
              ))
            )}
          </section>
          <Button
            variant="primary"
            className="mt-4 min-h-12 w-full"
            onClick={() => setOpen(true)}
            // No leave policy applies: nothing can be requested (the note above says why).
            disabled={data.balances.length === 0}
            title={data.balances.length === 0 ? fm(slm.noPolicy) : undefined}
            data-request=""
          >
            {fm(slm.request)}
          </Button>
          <h2 className="mt-6 text-base font-bold">{fm(slm.requests)}</h2>
          {data.requests.length === 0 ? (
            <p className="mt-2 text-sm text-fg-muted">{fm(slm.noRequests)}</p>
          ) : (
            <ul className="mt-2 grid gap-2">
              {data.requests.map((request) => (
                <li
                  key={request.id}
                  className="rounded-xl border border-border bg-surface p-3"
                  data-request-row={request.status}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="font-semibold">
                        {fm(slm.dates, {
                          start: date(request.start_date),
                          end: date(request.end_date),
                        })}
                      </p>
                      <p className="text-xs text-fg-muted">
                        {fm(slm.kind, {
                          policy: request.policy.name,
                          days: fm(lm.days, { days: request.days, count: Number(request.days) }),
                        })}
                      </p>
                    </div>
                    <Badge tone={STATUS_TONE[request.status]}>
                      {STATUS_ICON[request.status]} {fm(lm.status, { status: request.status })}
                    </Badge>
                  </div>
                  {request.status === "rejected" && request.decision_reason ? (
                    <p className="mt-1 text-xs text-fg-danger">
                      {fm(slm.reason, { reason: request.decision_reason })}
                    </p>
                  ) : null}
                  {request.allowed_actions.includes("cancelled") ? (
                    <Button
                      variant="secondary"
                      size="sm"
                      className="mt-2 min-h-11"
                      onClick={() => void cancel(request)}
                    >
                      {fm(slm.cancel)}
                    </Button>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
        </>
      )}
      <RequestModal
        org={org}
        open={open}
        onOpenChange={setOpen}
        worker={{ id: me.worker.id, name: me.worker.name }}
        source={source}
        onFiled={() => {
          setNotice(fm(slm.filed));
          reload();
        }}
      />
    </div>
  );
}

export function LeaveScreen({ org }: Readonly<{ org: string }>) {
  return (
    <SelfServiceFrame org={org} tab="leave">
      {(me) => <MyLeave org={org} me={me} />}
    </SelfServiceFrame>
  );
}
