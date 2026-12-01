"use client";

/**
 * The loan's Postings tab (FN-03-T14, wireframe FN-03.1).
 *
 * - **Settings strip** — how the payments post (automatically, when the bank line is matched,
 *   only when someone confirms), the grace days before a payment is overdue and the late fee;
 *   the organisation's month-end accrual setting (read only here).
 * - **Tie-out strip** — the loan account's ledger balance against the schedule after the last
 *   posted payment, with the difference ("Ties out" / "Doesn't tie out" — text, not colour).
 * - **Overdue**, **Held** (the lock's message), **Upcoming** and **Posted** sections; every
 *   journal number opens the journal entry; "Post now" posts a payment through the same service
 *   as the daily job (once: a payment posted meanwhile answers its journal).
 *
 * `children` renders under the sections (the bank-line suggestions and the lender statement
 * match plug in there).
 */
import {
  Badge,
  Button,
  ErrorState,
  Input,
  Select,
  Skeleton,
  formatDate,
  formatMoney,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useState, type ReactNode } from "react";

import { useFormatMessage } from "@/i18n";
import type { AppLocale } from "@/i18n/locales";

import {
  postingsApi,
  type Posting,
  type PostingMode,
  type Postings,
  type UpcomingLine,
} from "./api";
import { pm } from "./messages";

export interface LoanPostingsProps {
  org: string;
  id: string;
  children?: (postings: Postings, reload: () => void) => ReactNode;
}

const MODES: PostingMode[] = ["bank_match", "auto", "manual"];

function useMoney() {
  const locale = useLocale() as AppLocale;
  return useCallback(
    (value: string | null) => (value === null ? "—" : formatMoney(value, { locale })),
    [locale],
  );
}

function useDay() {
  const locale = useLocale() as AppLocale;
  return useCallback(
    (value: string | null) => (value ? formatDate(value, { locale }) : "—"),
    [locale],
  );
}

function SettingsStrip({
  org,
  postings,
  onSaved,
}: {
  org: string;
  postings: Postings;
  onSaved: (message: string) => void;
}) {
  const fm = useFormatMessage();
  const [mode, setMode] = useState<PostingMode>(postings.loan.posting_mode);
  const [grace, setGrace] = useState(String(postings.loan.overdue_grace_days));
  const [fee, setFee] = useState(postings.loan.late_fee_amount ?? "");
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true);
    const result = await postingsApi.settings(org, postings.loan.id, {
      posting_mode: mode,
      overdue_grace_days: Number(grace),
      late_fee_amount: fee.trim() === "" ? null : fee.trim(),
    });
    setBusy(false);
    if (result.status === 200) onSaved(fm(pm.saved));
  };
  return (
    <section
      aria-label={fm(pm.settings)}
      className="flex flex-wrap items-end gap-4 rounded-md border border-border bg-surface-muted p-3"
      data-testid="posting-settings"
    >
      <div className="flex flex-col gap-1">
        <span id="posting-mode-label" className="text-sm text-fg-muted">
          {fm(pm.mode)}
        </span>
        <Select
          aria-labelledby="posting-mode-label"
          value={mode}
          onValueChange={(value) => setMode(value as PostingMode)}
          options={MODES.map((value) => ({ value, label: fm(pm.modeOption, { mode: value }) }))}
        />
      </div>
      <label className="flex flex-col gap-1 text-sm text-fg-muted">
        {fm(pm.grace)}
        <Input
          type="number"
          min={0}
          max={90}
          value={grace}
          onChange={(event) => setGrace(event.target.value)}
          className="w-24"
          numeric
        />
      </label>
      <label className="flex flex-col gap-1 text-sm text-fg-muted">
        {fm(pm.lateFee)}
        <Input
          inputMode="decimal"
          value={fee}
          placeholder={fm(pm.lateFeeHint)}
          onChange={(event) => setFee(event.target.value)}
          className="w-36"
          numeric
          prefix="$"
        />
      </label>
      <Button variant="secondary" onClick={() => void save()} loading={busy}>
        {fm(pm.save)}
      </Button>
      <p className="text-sm text-fg-muted">
        {fm(pm.accrual, { on: String(postings.settings.accrue_loan_interest) })}
      </p>
    </section>
  );
}

function TieoutStrip({ postings }: { postings: Postings }) {
  const fm = useFormatMessage();
  const money = useMoney();
  const tie = postings.tieout;
  if (!tie) return null;
  const ok = Number(tie.difference) === 0;
  return (
    <p
      role="status"
      data-testid="tieout"
      className={`flex flex-wrap items-center gap-2 rounded-md border p-3 text-sm ${ok ? "border-border" : "border-border-danger bg-surface-danger-subtle"}`}
    >
      <Badge tone={ok ? "success" : "danger"}>{fm(ok ? pm.tieoutOk : pm.tieoutOff)}</Badge>
      <span>
        {fm(pm.tieout, {
          account: tie.account ?? "—",
          ledger: money(tie.ledger),
          last: tie.last_posted ?? "—",
          schedule: money(tie.schedule),
          difference: money(tie.difference),
        })}
      </span>
    </p>
  );
}

function JournalLinkText({ org, posting }: { org: string; posting: Posting }) {
  const fm = useFormatMessage();
  const day = useDay();
  const money = useMoney();
  if (!posting.entry) return <span className="text-fg-muted">{posting.hold_message}</span>;
  return (
    <span className="inline-flex flex-wrap items-center gap-1">
      <Link href={`/o/${org}/accounting/journals/${posting.entry.id}`} className="underline">
        {fm(pm.journal, { label: posting.entry.label || String(posting.entry.number ?? "") })}
      </Link>
      <span className="text-fg-muted">
        {fm(pm.dotted, { text: fm(pm.source, { source: posting.source }) })}
      </span>
      {posting.kind === "accrual" && posting.reverse_on ? (
        <span className="text-fg-muted">
          {fm(pm.dotted, { text: fm(pm.reverses, { date: day(posting.reverse_on) }) })}
        </span>
      ) : null}
      {posting.kind === "statement_interest" && posting.calculated_interest ? (
        <span className="text-fg-muted">
          {fm(pm.dotted, {
            text: fm(pm.variance, {
              calculated: money(posting.calculated_interest),
              variance: money(posting.variance),
            }),
          })}
        </span>
      ) : null}
    </span>
  );
}

interface Row {
  key: string;
  n: number | null;
  label: string;
  date: string;
  payment: string;
  interest: string;
  principal: string;
  fee: string;
  chip: ReactNode;
  detail: ReactNode;
  postable: boolean;
}

function Section({
  title,
  rows,
  testId,
  onPost,
  busy,
}: {
  title: string;
  rows: Row[];
  testId: string;
  onPost: (n: number) => void;
  busy: number | null;
}) {
  const fm = useFormatMessage();
  const money = useMoney();
  const day = useDay();
  const headingId = `${testId}-heading`;
  return (
    <section aria-labelledby={headingId} data-testid={testId} className="flex flex-col gap-2">
      <h3 id={headingId} className="text-base font-semibold">
        {title}
      </h3>
      {rows.length === 0 ? (
        <p className="text-sm text-fg-muted">{fm(pm.none)}</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm" aria-labelledby={headingId}>
            <thead>
              <tr className="border-b border-border text-left text-fg-muted">
                <th scope="col" className="p-2 text-right">
                  {fm(pm.colNumber)}
                </th>
                <th scope="col" className="p-2">
                  {fm(pm.colDate)}
                </th>
                <th scope="col" className="p-2 text-right">
                  {fm(pm.colPayment)}
                </th>
                <th scope="col" className="p-2 text-right">
                  {fm(pm.colInterest)}
                </th>
                <th scope="col" className="p-2 text-right">
                  {fm(pm.colPrincipal)}
                </th>
                <th scope="col" className="p-2 text-right">
                  {fm(pm.colFee)}
                </th>
                <th scope="col" className="p-2">
                  {fm(pm.colStatus)}
                </th>
                <th scope="col" className="p-2">
                  {fm(pm.colDetail)}
                </th>
                <th scope="col" className="p-2">
                  <span className="sr-only">{fm(pm.colActions)}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.key} className="border-b border-border" data-row={row.key}>
                  <td className="p-2 text-right tabular-nums">{row.label}</td>
                  <td className="p-2">{day(row.date)}</td>
                  <td className="p-2 text-right tabular-nums">{money(row.payment)}</td>
                  <td className="p-2 text-right tabular-nums">{money(row.interest)}</td>
                  <td className="p-2 text-right tabular-nums">{money(row.principal)}</td>
                  <td className="p-2 text-right tabular-nums">
                    {money(Number(row.fee) ? row.fee : null)}
                  </td>
                  <td className="p-2">{row.chip}</td>
                  <td className="p-2">{row.detail}</td>
                  <td className="p-2 text-right">
                    {row.postable && row.n !== null ? (
                      <Button
                        size="sm"
                        variant="secondary"
                        aria-label={fm(pm.postNowLabel, { n: row.n })}
                        loading={busy === row.n}
                        onClick={() => onPost(row.n as number)}
                      >
                        {fm(pm.postNow)}
                      </Button>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function postingRow(org: string, posting: Posting, chip: ReactNode, postable: boolean): Row {
  return {
    key: posting.id,
    n: posting.n,
    label:
      posting.kind === "payment" ? String(posting.n ?? "") : posting.kind === "accrual" ? "A" : "S",
    date: posting.date,
    payment: posting.payment,
    interest: posting.interest,
    principal:
      posting.kind === "payment"
        ? String(Number(posting.principal) + Number(posting.extra))
        : "0.00",
    fee: posting.fee,
    chip,
    detail: <JournalLinkText org={org} posting={posting} />,
    postable,
  };
}

function upcomingRow(line: UpcomingLine, chip: ReactNode, postable: boolean): Row {
  return {
    key: `n${line.n}`,
    n: line.n,
    label: String(line.n),
    date: line.date,
    payment: line.payment,
    interest: line.interest,
    principal: line.principal,
    fee: "0.00",
    chip,
    detail: null,
    postable,
  };
}

export function PostingsSections({
  org,
  postings,
  reload,
}: {
  org: string;
  postings: Postings;
  reload: () => void;
}) {
  const fm = useFormatMessage();
  const [busy, setBusy] = useState<number | null>(null);
  const [message, setMessage] = useState("");
  const [refusal, setRefusal] = useState("");
  const active = postings.loan.status === "active" && !postings.loan.is_revolving;
  const post = async (n: number) => {
    setBusy(n);
    setRefusal("");
    const result = await postingsApi.postLine(org, postings.loan.id, n);
    setBusy(null);
    if (result.status === 201 || result.status === 200) {
      const label = result.body.entry?.label ?? "";
      setMessage(fm(result.status === 201 ? pm.postedNow : pm.alreadyPosted, { n, label }));
      reload();
    } else {
      setRefusal(result.body.detail ?? fm(pm.postFailed));
      if (result.status === 409) reload();
    }
  };
  const chip = (status: string) => (
    <Badge
      tone={
        status === "posted"
          ? "success"
          : status === "held"
            ? "warning"
            : status === "overdue"
              ? "danger"
              : "neutral"
      }
    >
      {fm(pm.status, { status })}
    </Badge>
  );
  return (
    <div className="flex flex-col gap-6">
      <p role="status" aria-live="polite" className="text-sm" data-testid="postings-message">
        {message}
      </p>
      {refusal ? (
        <p
          role="alert"
          className="rounded-md border border-border-danger bg-surface-danger-subtle p-3 text-sm"
          data-testid="postings-refusal"
        >
          {refusal}
        </p>
      ) : null}
      <Section
        title={fm(pm.overdue, { count: postings.overdue.length })}
        testId="postings-overdue"
        busy={busy}
        onPost={(n) => void post(n)}
        rows={postings.overdue.map((p) =>
          postingRow(
            org,
            p,
            <Badge tone="danger">{fm(pm.overdueDays, { days: p.days_overdue ?? 0 })}</Badge>,
            active,
          ),
        )}
      />
      {postings.held.length ? (
        <Section
          title={fm(pm.held, { count: postings.held.length })}
          testId="postings-held"
          busy={busy}
          onPost={(n) => void post(n)}
          rows={postings.held.map((p) =>
            postingRow(org, p, chip("held"), active && p.kind === "payment"),
          )}
        />
      ) : null}
      <Section
        title={fm(pm.upcoming)}
        testId="postings-upcoming"
        busy={busy}
        onPost={(n) => void post(n)}
        rows={postings.upcoming.map((line) => upcomingRow(line, chip("scheduled"), active))}
      />
      <Section
        title={fm(pm.posted, { count: postings.posted.length })}
        testId="postings-posted"
        busy={busy}
        onPost={() => undefined}
        rows={postings.posted.map((p) =>
          postingRow(org, p, <Badge tone="success">{fm(pm.kind, { kind: p.kind })}</Badge>, false),
        )}
      />
    </div>
  );
}

export function LoanPostings({ org, id, children }: LoanPostingsProps) {
  const fm = useFormatMessage();
  const [postings, setPostings] = useState<Postings | null>(null);
  const [failed, setFailed] = useState(false);
  const [saved, setSaved] = useState("");
  const load = useCallback(async () => {
    const result = await postingsApi.get(org, id);
    if (result.status === 200) {
      setPostings(result.body);
      setFailed(false);
    } else setFailed(true);
  }, [org, id]);
  useEffect(() => {
    void load();
  }, [load]);
  const reload = useCallback(() => void load(), [load]);
  if (failed) {
    return <ErrorState title={fm(pm.loadFailed)} retryLabel={fm(pm.retry)} onRetry={reload} />;
  }
  if (!postings) {
    return (
      <div role="status" aria-label={fm(pm.loading)} className="flex flex-col gap-2">
        <Skeleton shape="block" height={48} />
        <Skeleton shape="block" height={160} />
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-4" data-testid="loan-postings">
      <h2 className="text-lg font-semibold">{fm(pm.title)}</h2>
      <SettingsStrip
        key={`${postings.loan.posting_mode}-${postings.loan.overdue_grace_days}-${postings.loan.late_fee_amount}`}
        org={org}
        postings={postings}
        onSaved={(text) => {
          setSaved(text);
          reload();
        }}
      />
      <p role="status" aria-live="polite" className="sr-only">
        {saved}
      </p>
      <TieoutStrip postings={postings} />
      <PostingsSections org={org} postings={postings} reload={reload} />
      {children?.(postings, reload)}
    </div>
  );
}
