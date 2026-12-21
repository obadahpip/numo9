"use client";

/**
 * Self-service home (M-06-T06, wireframe m06-500 frame 1), `/o/:org/me`: big, plain-language
 * cards from **one** request (`GET …/me` — the home loads in one round trip, target < 1.5 s):
 *
 * - **Latest pay** — take-home pay first ("net pay" as the secondary term), pay date, gross; opens
 *   the stub (M-06-T07, `/o/:org/me/pay?stub=<id>`);
 * - **Vacation balance** — available days and days waiting for approval;
 * - **Documents** — tax slips (latest year) and HR policies to acknowledge; opens your tax slips
 *   (M-06-T08, `/o/:org/me/slips`);
 * - **Submit claim** — camera first ("Snap a receipt"), your claims' counts;
 * - **Timesheet** — this week's hours and entries still to submit.
 *
 * A card whose section isn't in the organisation's package (or that a terminated employee no
 * longer has) isn't shown — never a 402 panel on the home. Cards are links with 48 px+ targets;
 * amounts use the locale's money format; nothing is coloured without words. The first time, the
 * onboarding tour opens over the cards (M-06-T11).
 */
import { formatDate, formatMoney, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useState, type ReactNode } from "react";

import { useFormatMessage } from "@/i18n";
import { formatMinutes } from "@/timesheets/duration";

import type { Me } from "./api";
import { shm } from "./messages";
import { OnboardingTour } from "./OnboardingTour";
import { SelfServiceFrame } from "./SelfServiceFrame";

const PLUS_GLYPH = "+";

function Card({
  title,
  href,
  wide = false,
  children,
  name,
}: Readonly<{ title: string; href?: string; wide?: boolean; children: ReactNode; name: string }>) {
  const inner = (
    <>
      <h2 className="text-sm font-semibold text-fg-muted">{title}</h2>
      <div className="mt-2">{children}</div>
    </>
  );
  const box = `block min-h-24 rounded-xl border border-border bg-surface p-4 ${
    wide ? "sm:col-span-2" : ""
  }`;
  return href ? (
    <Link href={href} className={`${box} hover:border-border-strong`} data-card={name}>
      {inner}
    </Link>
  ) : (
    <section className={box} data-card={name} aria-label={title}>
      {inner}
    </section>
  );
}

export function HomeCards({ org, me }: Readonly<{ org: string; me: Me }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const money = (value: string) => formatMoney(value, { locale });
  const date = (iso: string) => formatDate(iso, { locale, timeZone: "America/Toronto" });
  const { cards, sections } = me;
  const name = me.worker.preferred_name || me.worker.legal_name.split(" ")[0] || me.worker.name;
  const pay = cards.latest_pay;
  const documents = cards.documents;
  return (
    <div data-me-home="">
      <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(shm.title, { name })}</h1>
      <p className="mt-1 max-w-3xl text-sm text-fg-muted">{fm(shm.intro)}</p>
      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        {sections.pay ? (
          <Card
            title={fm(shm.latestPay)}
            wide
            name="latest-pay"
            href={pay ? `/o/${org}/me/pay?stub=${pay.id}` : `/o/${org}/me/pay`}
          >
            {pay ? (
              <>
                <p className="text-3xl font-extrabold" data-take-home="">
                  {money(pay.net)}
                </p>
                <p className="mt-1 text-xs text-fg-muted">
                  {fm(shm.latestPayDetail, { date: date(pay.pay_date), gross: money(pay.gross) })}
                </p>
              </>
            ) : (
              <p className="text-sm text-fg-muted">{fm(shm.noPay)}</p>
            )}
          </Card>
        ) : null}
        {sections.leave ? (
          <Card title={fm(shm.vacation)} href={`/o/${org}/me/leave`} name="vacation">
            {cards.vacation ? (
              <>
                <p className="text-2xl font-extrabold">
                  {fm(shm.vacationDays, {
                    days: Number(cards.vacation.available),
                  })}
                </p>
                {Number(cards.vacation.pending) > 0 ? (
                  <p className="mt-1 text-xs font-semibold text-fg-warning">
                    {fm(shm.vacationPending, { days: Number(cards.vacation.pending) })}
                  </p>
                ) : null}
              </>
            ) : (
              <p className="text-sm text-fg-muted">{fm(shm.noVacation)}</p>
            )}
          </Card>
        ) : null}
        {sections.pay || sections.documents ? (
          <Card
            title={fm(shm.documents)}
            name="documents"
            href={sections.pay ? `/o/${org}/me/slips` : undefined}
          >
            {documents.slips !== undefined ? (
              <p className="text-lg font-bold">
                {fm(shm.slips, { count: documents.slips })}
                {documents.latest_slip_year ? (
                  <span className="ml-2 text-xs font-normal text-fg-muted">
                    {fm(shm.latestSlips, { year: String(documents.latest_slip_year) })}
                  </span>
                ) : null}
              </p>
            ) : null}
            {documents.to_acknowledge ? (
              <p className="mt-1 text-xs font-semibold text-fg-warning">
                {fm(shm.toAcknowledge, { count: documents.to_acknowledge })}
              </p>
            ) : null}
          </Card>
        ) : null}
        {sections.claims && cards.claims ? (
          <Card title={fm(shm.claim)} href={`/o/${org}/me/claims/new`} name="claim">
            <p className="text-lg font-bold">
              {PLUS_GLYPH} {fm(shm.snapReceipt)}
            </p>
            <p className="mt-1 text-xs text-fg-muted">
              {fm(shm.claimCounts, {
                submitted: cards.claims.submitted,
                draft: cards.claims.draft,
              })}
            </p>
          </Card>
        ) : null}
        {sections.timesheets && cards.timesheet ? (
          <Card title={fm(shm.timesheet)} href={`/o/${org}/me/timesheets`} name="timesheet">
            <p className="text-lg font-bold">
              {fm(shm.weekHours, { hours: formatMinutes(cards.timesheet.minutes) })}
            </p>
            <p className="mt-1 text-xs text-fg-muted">
              {fm(shm.weekDrafts, { count: cards.timesheet.drafts })}
            </p>
          </Card>
        ) : null}
      </div>
    </div>
  );
}

/** The cards, and the first-login tour until it's finished or skipped (M-06-T11). */
function Home({ org, me }: Readonly<{ org: string; me: Me }>) {
  const [touring, setTouring] = useState(!me.tour_completed);
  return (
    <>
      <HomeCards org={org} me={me} />
      {touring ? (
        <OnboardingTour
          org={org}
          organisation={me.organisation.name}
          onDone={() => setTouring(false)}
        />
      ) : null}
    </>
  );
}

export function SelfServiceHome({ org }: Readonly<{ org: string }>) {
  return (
    <SelfServiceFrame org={org} tab="home">
      {(me) => <Home org={org} me={me} />}
    </SelfServiceFrame>
  );
}
