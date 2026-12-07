"use client";

/**
 * Trial / grace / read-only notices of the portal (O-05-T15; U-04, U-05): under the header, one
 * sentence explaining the state and what to do — never blocking reading. Read-only says what still
 * works (view and export) and why it is read-only; the owner gets the action (choose a package,
 * update the payment, export the data), everyone else the explanation. Driven by the session's
 * `state` (U-03 entitlements).
 */
import { formatDate, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";

import { useFormatMessage, type MessageDescriptor } from "@/i18n";

import type { PortalSession } from "./api";
import { pq } from "./gateMessages";

const REASONS: Record<string, MessageDescriptor> = {
  trial_ended: pq.reasonTrialEnded,
  payment_failed: pq.reasonPaymentFailed,
  cancelled: pq.reasonCancelled,
};

const LINK =
  "inline-flex min-h-touch-target items-center rounded-md border border-border-strong bg-surface px-3 text-sm font-medium";

export function StateNotice({ session }: { session: PortalSession }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const { state } = session;
  const org = session.organisation.id;
  const owner = session.person.role === "owner" && !session.view_as;
  const billing = `/o/${org}/settings/subscription`;
  let text: string | null = null;
  const actions: { href: string; label: string }[] = [];
  if (state.mode === "read_only") {
    text = fm(pq.bannerReadOnly, { reason: fm(REASONS[state.reason] ?? pq.reasonOther) });
    if (owner) {
      actions.push({
        href: billing,
        label: fm(state.reason === "trial_ended" ? pq.actionChoose : pq.actionPay),
      });
      actions.push({ href: billing, label: fm(pq.export) });
    }
  } else if (state.reason === "past_due" && state.grace_until) {
    text = fm(pq.bannerGrace, { date: formatDate(new Date(state.grace_until), { locale }) });
    if (owner) actions.push({ href: billing, label: fm(pq.actionPay) });
  } else if (state.reason === "trialing" && state.trial_days_left !== null) {
    text = fm(pq.bannerTrial, { days: state.trial_days_left });
    if (owner) actions.push({ href: billing, label: fm(pq.actionChoose) });
  }
  if (text === null) return null;
  const tone = state.mode === "read_only" || state.reason === "past_due";
  return (
    <div
      role="region"
      aria-label={text}
      data-state-notice={state.mode === "read_only" ? "read_only" : state.reason}
      className={
        tone
          ? "border-b border-border-strong bg-surface-warning-subtle"
          : "border-b border-border bg-surface-accent-subtle"
      }
    >
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-3 px-4 py-2">
        <p className="flex-1 text-sm font-medium">{text}</p>
        {actions.map((action) => (
          <a key={action.label} href={action.href} className={LINK}>
            {action.label}
          </a>
        ))}
      </div>
    </div>
  );
}
