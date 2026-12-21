"use client";

/**
 * Self-service claims and time (M-06-T10, wireframe m06-501 frames 2–3) — the E-04 and J-02
 * components in employee scope:
 *
 * - `ClaimsScreen`, `/o/:org/me/claims`: **Snap a receipt** (full width, camera first on phones)
 *   opens `/o/:org/me/claims/new`; your claims only (`GET …/me/claims`) with status chips (icon +
 *   word), totals, and Edit on drafts and rejected claims;
 * - `ClaimFormScreen`, `/o/:org/me/claims/new` and `…/:id/edit`: the E-04 `ExpenseClaimForm`
 *   reused as it is — the claimant is you (no claimant picker: the form never sends one), receipt
 *   photos with the A-06 upload, mileage at the CRA rate — and a submitted claim returns to your
 *   claims (`returnTo`);
 * - `TimesheetScreen`, `/o/:org/me/timesheets`: the J-02 `WeekGrid` with `ownOnly` (no person
 *   picker even for someone who manages time; approved hours reach the next pay run, gap 51).
 */
import { Badge, EmptyState, ErrorState, formatMoney, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";
import type { ClaimStatus } from "@/purchases/expenses/api";
import { ExpenseClaimForm } from "@/purchases/expenses/ExpenseClaimForm";
import { WeekGrid } from "@/timesheets/WeekGrid";

import { meApi, type MeClaims } from "./api";
import { scm } from "./claimsMessages";
import { snm } from "./messages";
import { SelfServiceFrame } from "./SelfServiceFrame";

const ICON: Record<ClaimStatus, string> = {
  draft: "✎",
  submitted: "◷",
  approved: "✓",
  rejected: "✕",
  paid: "✓",
};
const TONE = {
  draft: "neutral",
  submitted: "warning",
  approved: "success",
  rejected: "danger",
  paid: "success",
} as const;
const EDITABLE: ClaimStatus[] = ["draft", "rejected"];
const CAMERA_GLYPH = "◉";
const PRIMARY = `flex min-h-14 w-full items-center justify-center rounded-md border border-fg bg-surface-accent px-4 text-base font-bold text-fg-on-accent hover:bg-surface-accent-hover`;

export function MyClaims({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [data, setData] = useState<MeClaims | null>(null);
  const [failed, setFailed] = useState(false);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let live = true;
    void meApi.claims(org).then((r) => {
      if (!live) return;
      if (r.status === 200) setData(r.body);
      setFailed(r.status !== 200);
    });
    return () => {
      live = false;
    };
  }, [org, tick]);
  if (failed)
    return (
      <ErrorState
        title={fm(scm.failed)}
        retryLabel={fm(snm.retry)}
        onRetry={() => setTick((n) => n + 1)}
      />
    );
  return (
    <div data-me-claims="">
      <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(scm.title)}</h1>
      <Link href={`/o/${org}/me/claims/new`} className={`${PRIMARY} mt-3`} data-snap="">
        {CAMERA_GLYPH} {fm(scm.snap)}
      </Link>
      <p className="mt-2 text-sm text-fg-muted">{fm(scm.intro)}</p>
      {data === null ? null : data.results.length === 0 ? (
        <EmptyState title={fm(scm.empty)} compact />
      ) : (
        <ul className="mt-4 grid gap-2">
          {data.results.map((claim) => (
            <li
              key={claim.id}
              className="rounded-xl border border-border bg-surface p-3"
              data-claim={claim.status}
            >
              <div className="flex items-start justify-between gap-2">
                <p className="font-semibold">
                  {claim.number
                    ? fm(scm.numbered, { number: claim.number, title: claim.title })
                    : claim.title}
                </p>
                <p className="font-bold">{formatMoney(claim.total, { locale })}</p>
              </div>
              <div className="mt-2 flex items-center justify-between gap-2">
                <Badge tone={TONE[claim.status]}>
                  {ICON[claim.status]} {fm(scm.status, { status: claim.status })}
                </Badge>
                {EDITABLE.includes(claim.status) ? (
                  <Link
                    href={`/o/${org}/me/claims/${claim.id}/edit`}
                    className="inline-flex min-h-11 items-center px-2 text-sm font-semibold text-fg-link underline"
                  >
                    {fm(scm.edit)}
                  </Link>
                ) : null}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function ClaimsScreen({ org }: Readonly<{ org: string }>) {
  return (
    <SelfServiceFrame org={org} tab="claims">
      {() => <MyClaims org={org} />}
    </SelfServiceFrame>
  );
}

export function ClaimFormScreen({
  org,
  id,
  navigate,
}: Readonly<{ org: string; id?: string; navigate?: (href: string) => void }>) {
  return (
    <SelfServiceFrame org={org} tab="claims">
      {() => (
        <div data-me-claim-form="">
          <ExpenseClaimForm
            org={org}
            id={id}
            navigate={navigate}
            returnTo={`/o/${org}/me/claims`}
          />
        </div>
      )}
    </SelfServiceFrame>
  );
}

export function TimesheetScreen({
  org,
  initialWeek,
}: Readonly<{ org: string; initialWeek?: string }>) {
  const fm = useFormatMessage();
  return (
    <SelfServiceFrame org={org} tab="timesheets">
      {() => (
        <div data-me-timesheet="">
          <p className="mb-3 text-sm text-fg-muted">{fm(scm.timeIntro)}</p>
          <WeekGrid org={org} initialWeek={initialWeek} ownOnly />
        </div>
      )}
    </SelfServiceFrame>
  );
}
