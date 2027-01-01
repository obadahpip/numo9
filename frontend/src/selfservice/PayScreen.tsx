"use client";

/**
 * Self-service pay stubs (M-06-T07, wireframe m06-500 frames 2–3), `/o/:org/me/pay` (`?stub=<id>`
 * opens one): the segmented control Pay stubs / Tax slips, the list of your stubs — your lines of
 * **posted** pay runs, newest first, a year filter when there are several years; each row (the
 * whole row is the target, 48 px+) shows the pay date, run type and period and the take-home pay —
 * and the stub viewer: take-home pay first with "Net pay" as the secondary term, period / run
 * type / run number, a re-issued stub's notice (version and reason), earnings (hours × rate),
 * taxable benefits, deductions with the statutory names (CPP, EI, income tax…), reimbursements,
 * the totals — the register's line figures —, year to date, where the pay went (masked account)
 * and **Download PDF** (the issued N-05 stub, a 5-minute signed link; shown only when the stub
 * exists). On a phone the viewer replaces the list (with a way back); from `md` it sits beside it.
 * Another employee's stub id answers 404 → "isn't in your self-service".
 */
import { Button, EmptyState, ErrorState, Skeleton, formatDate, formatMoney } from "@numo9/ui";
import type { AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { Fragment, useCallback, useEffect, useState, type ReactNode } from "react";

import { useFormatMessage, type MessageDescriptor } from "@/i18n";

import { meApi, type StubDetailBody, type StubItem, type StubRow } from "./api";
import { snm } from "./messages";
import { spm } from "./payMessages";
import { SelfServiceFrame } from "./SelfServiceFrame";

type Tab = "stubs" | "slips";

const DOT = " · ";
const ALL_YEARS = "—";

/** Pay stubs / Tax slips — a segmented control of two links (`aria-current` on the current one). */
export function PaySwitch({ org, current }: Readonly<{ org: string; current: Tab }>) {
  const fm = useFormatMessage();
  const items: { key: Tab; href: string; label: MessageDescriptor }[] = [
    { key: "stubs", href: `/o/${org}/me/pay`, label: spm.stubsTab },
    { key: "slips", href: `/o/${org}/me/slips`, label: spm.slipsTab },
  ];
  return (
    <nav aria-label={fm(spm.switchLabel)} className="mb-4" data-pay-switch="">
      <ul className="inline-flex rounded-lg border border-border p-1">
        {items.map((item) => {
          const active = item.key === current;
          return (
            <li key={item.key}>
              <Link
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={`flex min-h-11 items-center rounded-md px-4 text-sm ${
                  active ? "bg-surface-raised font-semibold text-fg shadow-sm" : "text-fg-muted"
                }`}
              >
                {fm(item.label)}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

export function usePayFormat() {
  const locale = useLocale() as AppLocale;
  return {
    money: (value: string | null | undefined) => formatMoney(value ?? "0", { locale }),
    date: (iso: string) => formatDate(iso, { locale, timeZone: "America/Toronto" }),
  };
}

const CODE_LABEL: Record<string, MessageDescriptor> = {
  cpp: spm.cpp,
  cpp2: spm.cpp2,
  qpp: spm.qpp,
  qpp2: spm.qpp2,
  ei: spm.ei,
  qpip: spm.qpip,
  income_tax: spm.income_tax,
  federal_tax: spm.federal_tax,
  provincial_tax: spm.provincial_tax,
  quebec_tax: spm.quebec_tax,
};

function Section({
  title,
  items,
  total,
}: Readonly<{ title: string; items: StubItem[]; total?: ReactNode }>) {
  const fm = useFormatMessage();
  const { money } = usePayFormat();
  if (!items.length) return null;
  return (
    <section className="border-t border-border pt-3" data-stub-section={title}>
      <h3 className="text-sm font-semibold">{title}</h3>
      <ul className="mt-1">
        {items.map((item, index) => {
          const label = CODE_LABEL[item.code] ? fm(CODE_LABEL[item.code]!) : item.label;
          return (
            <li
              key={`${item.code}-${index}`}
              className="flex items-start justify-between gap-3 py-1"
            >
              <span className="text-sm">
                {label}
                {item.quantity && item.rate && Number(item.quantity) !== 0 ? (
                  <span className="block text-xs text-fg-muted">
                    {fm(spm.quantity, {
                      quantity: Number(item.quantity).toLocaleString(),
                      rate: money(item.rate),
                    })}
                  </span>
                ) : null}
              </span>
              <span className="text-sm tabular-nums">{money(item.amount)}</span>
            </li>
          );
        })}
      </ul>
      {total}
    </section>
  );
}

function TotalRow({
  label,
  value,
  strong = false,
}: Readonly<{ label: string; value: string; strong?: boolean }>) {
  return (
    <p
      className={`flex justify-between gap-3 py-1 text-sm ${strong ? "font-bold" : "font-semibold"}`}
    >
      <span>{label}</span>
      <span className="tabular-nums" data-total={label}>
        {value}
      </span>
    </p>
  );
}

export function StubView({
  org,
  stub,
  onBack,
}: Readonly<{ org: string; stub: StubDetailBody; onBack?: () => void }>) {
  const fm = useFormatMessage();
  const { money, date } = usePayFormat();
  const [error, setError] = useState("");
  const download = async () => {
    setError("");
    const answer = await meApi.stubPdf(org, stub.id);
    if (answer.status === 200 && answer.body && "url" in answer.body) {
      window.location.assign(String(answer.body.url));
      return;
    }
    setError(fm(spm.downloadFailed));
  };
  const statutory = Object.entries(stub.year_to_date.statutory);
  return (
    <article
      className="flex flex-col gap-3 rounded-xl border border-border bg-surface p-4"
      data-stub-view=""
    >
      {onBack ? (
        <button
          type="button"
          className="min-h-11 self-start text-sm underline md:hidden"
          onClick={onBack}
        >
          {fm(spm.back)}
        </button>
      ) : null}
      <header>
        <h2 className="text-lg font-bold">{fm(spm.stubHeading, { date: date(stub.pay_date) })}</h2>
        <p className="text-xs text-fg-muted">
          {fm(spm.period, {
            start: date(stub.period_start),
            end: date(stub.period_end),
            type: stub.run_type_label,
            number: stub.run_number,
          })}
        </p>
      </header>
      <div>
        <p className="text-sm text-fg-muted">{fm(spm.takeHome)}</p>
        <p className="figure text-3xl" data-stub-net="">
          {money(stub.net)}
        </p>
        <p className="text-xs text-fg-muted">
          {fm(spm.netPay)}
          {DOT}
          {stub.pay_method === "direct_deposit" && stub.deposit
            ? fm(spm.depositedTo, { account: stub.deposit })
            : fm(spm.paidByCheque)}
        </p>
      </div>
      {stub.stub?.reissued ? (
        <p
          role="note"
          className="rounded-lg border border-border bg-surface-warning-subtle p-3 text-sm"
        >
          {fm(spm.reissued, { version: stub.stub.version, reason: stub.stub.reason })}
        </p>
      ) : null}
      <Section
        title={fm(spm.earnings)}
        items={stub.earnings}
        total={<TotalRow label={fm(spm.gross)} value={money(stub.gross)} />}
      />
      <Section title={fm(spm.benefits)} items={stub.benefits} />
      <Section
        title={fm(spm.deductions)}
        items={stub.deductions}
        total={<TotalRow label={fm(spm.totalDeductions)} value={money(stub.totals.deductions)} />}
      />
      <Section title={fm(spm.reimbursements)} items={stub.reimbursements} />
      <div className="border-t border-border pt-2">
        <TotalRow label={fm(spm.netPay)} value={money(stub.net)} strong />
      </div>
      <section className="border-t border-border pt-3" data-ytd="">
        <h3 className="text-sm font-semibold">
          {fm(spm.yearToDate, { year: String(stub.year_to_date.year) })}
        </h3>
        <dl className="mt-1 grid grid-cols-2 gap-x-3 gap-y-1 text-sm">
          <dt>{fm(spm.gross)}</dt>
          <dd className="text-right tabular-nums">{money(stub.year_to_date.gross)}</dd>
          {statutory.map(([code, amount]) => (
            <Fragment key={code}>
              <dt>{CODE_LABEL[code] ? fm(CODE_LABEL[code]!) : code.toUpperCase()}</dt>
              <dd className="text-right tabular-nums">{money(amount)}</dd>
            </Fragment>
          ))}
          <dt>{fm(spm.totalDeductions)}</dt>
          <dd className="text-right tabular-nums">{money(stub.year_to_date.deductions)}</dd>
          <dt className="font-semibold">{fm(spm.netPay)}</dt>
          <dd className="text-right font-semibold tabular-nums">{money(stub.year_to_date.net)}</dd>
        </dl>
      </section>
      {stub.pdf_available ? (
        <Button variant="primary" className="min-h-12 self-start" onClick={() => void download()}>
          {fm(spm.download)}
        </Button>
      ) : null}
      {error ? (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
    </article>
  );
}

type Loaded<T> =
  { kind: "loading" } | { kind: "ready"; value: T } | { kind: "error" } | { kind: "missing" };

function StubList({ org, initialStub }: Readonly<{ org: string; initialStub?: string }>) {
  const fm = useFormatMessage();
  const { money, date } = usePayFormat();
  const [year, setYear] = useState<number | undefined>(undefined);
  const [list, setList] = useState<Loaded<{ years: number[]; results: StubRow[] }>>({
    kind: "loading",
  });
  const [selected, setSelected] = useState(initialStub ?? "");
  const [stub, setStub] = useState<Loaded<StubDetailBody> | null>(null);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let live = true;
    void meApi.stubs(org, year).then((answer) => {
      if (!live) return;
      setList(answer.status === 200 ? { kind: "ready", value: answer.body } : { kind: "error" });
    });
    return () => {
      live = false;
    };
  }, [org, year, tick]);

  useEffect(() => {
    if (!selected) {
      setStub(null);
      return;
    }
    let live = true;
    setStub({ kind: "loading" });
    void meApi.stub(org, selected).then((answer) => {
      if (!live) return;
      if (answer.status === 200 && answer.body && "earnings" in answer.body)
        setStub({ kind: "ready", value: answer.body as StubDetailBody });
      else setStub(answer.status === 404 ? { kind: "missing" } : { kind: "error" });
    });
    return () => {
      live = false;
    };
  }, [org, selected]);

  const open = useCallback(
    (id: string) => {
      setSelected(id);
      const url = id ? `/o/${org}/me/pay?stub=${id}` : `/o/${org}/me/pay`;
      window.history.replaceState(null, "", url);
    },
    [org],
  );

  if (list.kind === "loading")
    return (
      <div role="status" aria-live="polite" className="grid gap-2">
        <Skeleton shape="block" height={64} />
        <Skeleton shape="block" height={64} />
      </div>
    );
  if (list.kind !== "ready")
    return (
      <ErrorState
        title={fm(spm.loadFailed)}
        body=""
        retryLabel={fm(snm.retry)}
        onRetry={() => setTick((n) => n + 1)}
      />
    );
  const { years, results } = list.value;
  let viewer: ReactNode = (
    <p className="hidden text-sm text-fg-muted md:block">{fm(spm.pickStub)}</p>
  );
  if (stub?.kind === "loading") viewer = <Skeleton shape="block" height={320} />;
  else if (stub?.kind === "missing" || stub?.kind === "error")
    viewer = (
      <p role="alert" className="text-sm">
        {stub.kind === "missing" ? fm(spm.notFound) : fm(spm.loadFailed)}
      </p>
    );
  else if (stub?.kind === "ready")
    viewer = <StubView org={org} stub={stub.value} onBack={() => open("")} />;

  return (
    <div className="grid gap-4 md:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
      <section className={selected ? "hidden md:block" : ""} aria-labelledby="me-stubs-title">
        <div className="mb-2 flex items-center justify-between gap-2">
          <h1 id="me-stubs-title" className="page-title">
            {fm(spm.stubsTitle)}
          </h1>
          {years.length > 1 ? (
            <label className="flex items-center gap-2 text-sm">
              {fm(spm.year)}
              <select
                className="min-h-11 rounded-md border border-border bg-surface px-2"
                value={year ?? ""}
                onChange={(e) => setYear(e.target.value ? Number(e.target.value) : undefined)}
              >
                <option value="">{ALL_YEARS}</option>
                {years.map((y) => (
                  <option key={y} value={y}>
                    {y}
                  </option>
                ))}
              </select>
            </label>
          ) : null}
        </div>
        {results.length === 0 ? (
          <EmptyState title={fm(spm.noStubsTitle)} body={fm(spm.noStubsBody)} compact />
        ) : (
          <ul className="flex flex-col gap-2" data-stub-list="">
            {results.map((row) => (
              <li key={row.id}>
                <button
                  type="button"
                  aria-pressed={row.id === selected}
                  onClick={() => open(row.id)}
                  className={`flex min-h-14 w-full items-center justify-between gap-3 rounded-xl border p-3 text-left ${
                    row.id === selected
                      ? "border-transparent bg-tone-note text-tone-ink"
                      : "border-border bg-surface hover:bg-tone-wash"
                  }`}
                  data-stub-row={row.id}
                >
                  <span>
                    <span className="block font-semibold">{date(row.pay_date)}</span>
                    <span className="block text-xs text-fg-muted">
                      {fm(spm.rowPeriod, {
                        type: row.run_type_label,
                        start: date(row.period_start),
                        end: date(row.period_end),
                      })}
                      {row.stub?.reissued ? (
                        <>
                          {DOT}
                          {fm(spm.corrected)}
                        </>
                      ) : null}
                    </span>
                  </span>
                  <span className="text-lg font-bold tabular-nums">{money(row.net)}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
      <div className={selected ? "" : "hidden md:block"}>{viewer}</div>
    </div>
  );
}

export function PayStubsScreen({
  org,
  initialStub,
}: Readonly<{ org: string; initialStub?: string }>) {
  return (
    <SelfServiceFrame org={org} tab={null}>
      {() => (
        <>
          <PaySwitch org={org} current="stubs" />
          <StubList org={org} initialStub={initialStub} />
        </>
      )}
    </SelfServiceFrame>
  );
}
