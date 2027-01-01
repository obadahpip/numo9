"use client";

/**
 * Corporate tax computation (G-08-T15), `/o/:org/tax/corporate/:year` — wireframe G-08.1
 * (g08-280) and G-08.2 (g08-281).
 *
 * The computation of one tax year from the **tax book** (K-07 accent frame, "Tax book" label):
 * the status label — **Estimate for accountant review** until an accountant confirms, then
 * "Confirmed by … on …" — the version line, the **out-of-date banner** (the ledger, the CCA claim
 * or an input changed since the version: Recompute), the **input chips** (CCPC, business-limit
 * share and reduction, provinces with their allocation, instalments paid — each opens its dialog;
 * the loss to apply is typed in place, empty = the maximum) and the **waterfall** of the eight
 * sourced steps (`Waterfall`), with a summary on the side. Nothing is computed on the client: the
 * screen shows what the server computed and asks it to recompute. A 402 shows the gated panel
 * (Tax), a 404 says there is nothing to compute in that year.
 *
 * G-08-T16 (wireframes G-08.3 / G-08.4): Versions opens the versions list with the diff of the
 * chosen version; a draft that changed since the confirmed version shows "what changed" under
 * the chips; Confirm… (disabled while out of date) opens the dialog with the provision journal
 * preview and the attestation, and after confirming the label names who confirmed it with a link
 * to the posted journal.
 *
 * G-08-T20 (wireframe G-08.1 marker 9): the disclaimer under the computation — software, not tax
 * advice; rates as data awaiting the client's confirmation; what isn't included — in the server's
 * words (``numo9.corptax.disclaimer``), shown whether or not the year was computed.
 */
import {
  Badge,
  Button,
  ErrorState,
  Input,
  SkeletonTable,
  parseMoney,
  type AppLocale,
  type FeatureDecision,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useState, type ReactNode } from "react";

import { GatedPanel, decisionFromError } from "@/catalogue/Gated";
import { TaxBookFrame } from "@/components/TaxBook";
import { useFormatMessage } from "@/i18n";

import { corporateApi, corporateUrl, refusalMessage, type Computation } from "./api";
import { ConfirmDialog, ConfirmedNotice } from "./ConfirmDialog";
import { PaymentsDialog, ProfileDialog } from "./InputDialogs";
import { corporateMessages as m } from "./messages";
import { DiffTable, VersionsPanel } from "./VersionsPanel";
import { Waterfall, useDay, useMoney } from "./Waterfall";

type DialogName = "profile" | "payments" | "confirm" | null;

function Chip({ children, onClick }: { children: ReactNode; onClick?: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="rounded-full border border-border px-3 py-1 text-sm font-semibold hover:bg-surface-muted"
    >
      {children}
    </button>
  );
}

export function CorporateTaxScreen({ org, year }: { org: string; year: number }) {
  const fm = useFormatMessage();
  const money = useMoney();
  const day = useDay();
  const locale = useLocale() as AppLocale;
  const [data, setData] = useState<Computation | null>(null);
  const [missing, setMissing] = useState(false);
  const [loadFailed, setLoadFailed] = useState(false);
  const [gated, setGated] = useState<FeatureDecision | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [loss, setLoss] = useState<string | null>(null);
  const [dialog, setDialog] = useState<DialogName>(null);
  const [showVersions, setShowVersions] = useState(false);
  const [justConfirmed, setJustConfirmed] = useState(false);

  const load = useCallback(async () => {
    setLoadFailed(false);
    setMissing(false);
    const result = await corporateApi.get(org, year);
    if (result.status === 402) {
      setGated(decisionFromError(result.body));
      return;
    }
    if (result.status === 404) {
      setMissing(true);
      return;
    }
    if (result.status !== 200) {
      setLoadFailed(true);
      return;
    }
    setData(result.body);
  }, [org, year]);

  useEffect(() => {
    setData(null);
    void load();
  }, [load]);

  async function compute(body: { loss_to_apply?: string | null } = {}) {
    setBusy(true);
    setError(null);
    setNotice(null);
    const result = await corporateApi.compute(org, year, body);
    setBusy(false);
    if (result.status === 200) {
      setData(result.body);
      setLoss(null);
      setJustConfirmed(false);
      setNotice(fm(m.saved, { number: result.body.version?.number ?? 0 }));
      return;
    }
    setError(refusalMessage(result.body) ?? fm(m.failed));
  }

  function applyLoss() {
    const text = (loss ?? "").trim();
    if (text === "") {
      void compute({ loss_to_apply: null });
      return;
    }
    void compute({ loss_to_apply: parseMoney(text, { locale }) ?? text });
  }

  if (gated) return <GatedPanel decision={gated} headingLevel={1} />;
  if (missing) {
    return (
      <div className="flex flex-col gap-6">
        <h1 className="page-title">{fm(m.yearTitle, { year })}</h1>
        <p role="status" className="n9-none" data-size="page">
          {fm(m.notFound, { year })}
        </p>
      </div>
    );
  }
  if (loadFailed) {
    return <ErrorState title={fm(m.failed)} retryLabel={fm(m.retry)} onRetry={() => void load()} />;
  }
  if (!data) {
    return (
      <div aria-busy="true">
        <p className="sr-only" role="status">
          {fm(m.loading)}
        </p>
        <SkeletonTable rows={8} columns={2} />
      </div>
    );
  }
  const version = data.version;
  const steps = version?.steps;
  const inputs = version?.inputs;
  const yearEnd = data.year?.end ?? steps?.year.end ?? `${year}-12-31`;
  const confirmedNow = data.label === "confirmed" && version?.confirmed_by;
  return (
    <TaxBookFrame active>
      <div className="flex flex-col gap-6">
        <header className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex flex-col gap-1">
            <h1 className="page-title">{fm(m.title, { date: day(yearEnd) })}</h1>
            <p className="max-w-3xl text-sm text-fg-muted">{fm(m.intro)}</p>
            {steps ? (
              <p className="text-sm">
                {fm(m.year, {
                  start: day(steps.year.start),
                  end: day(steps.year.end),
                  days: steps.year.days,
                })}
              </p>
            ) : null}
            {steps?.year.is_short ? (
              <p className="text-sm text-fg-muted">
                {fm(m.shortYear, { fraction: steps.federal.terms.fraction })}
              </p>
            ) : null}
            {version ? (
              <p className="text-sm text-fg-muted" data-testid="corporate-version">
                {fm(m.versionLine, {
                  number: version.number,
                  status: fm(version.status === "confirmed" ? m.statusConfirmed : m.statusDraft),
                  date: day(version.computed_at),
                  name: version.computed_by?.name ?? "—",
                })}
              </p>
            ) : null}
          </div>
          <span className="flex flex-wrap items-center gap-3">
            {confirmedNow && version?.confirmed_at ? (
              <Badge tone="success" data-testid="corporate-label">
                {fm(m.confirmedBy, {
                  name: version.confirmed_by?.name ?? "",
                  date: day(version.confirmed_at),
                })}
              </Badge>
            ) : (
              <Badge tone="warning" data-testid="corporate-label">
                {fm(m.estimate)}
              </Badge>
            )}
            <Link className="underline" href={corporateUrl(org, year - 1)}>
              {fm(m.previousYear)}
            </Link>
            <Link className="underline" href={corporateUrl(org, year + 1)}>
              {fm(m.nextYear)}
            </Link>
          </span>
        </header>
        {notice ? (
          <p role="status" className="rounded-md bg-tone-note p-3 text-tone-ink">
            {notice}
          </p>
        ) : null}
        {error ? (
          <p
            role="alert"
            className="rounded-md border border-border-danger bg-surface-danger p-3 text-fg-danger"
          >
            {error}
          </p>
        ) : null}
        {data.stale && version ? (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-border-warning bg-surface-warning p-3"
            data-testid="corporate-stale"
          >
            <div className="flex flex-col">
              <strong>{fm(m.staleTitle, { number: version.number })}</strong>
              {(data.stale_reasons ?? []).map((reason) => (
                <span key={reason} className="text-sm">
                  {fm(
                    reason === "ledger"
                      ? m.staleLedger
                      : reason === "cca"
                        ? m.staleCca
                        : m.staleMarked,
                  )}
                </span>
              ))}
            </div>
            <Button variant="secondary" onClick={() => void compute()} disabled={busy}>
              {busy ? fm(m.computing) : fm(m.recompute)}
            </Button>
          </div>
        ) : null}
        {steps && steps.warnings.length > 0 ? (
          <ul className="flex flex-col gap-1 text-sm text-fg-warning">
            {steps.warnings.map((warning) => (
              <li key={warning.code}>{warning.message}</li>
            ))}
          </ul>
        ) : null}
        {!version ? (
          <div className="flex flex-col items-start gap-3">
            <p role="status">{fm(m.notComputed, { year })}</p>
            <Button variant="primary" onClick={() => void compute()} disabled={busy}>
              {busy ? fm(m.computing) : fm(m.compute)}
            </Button>
          </div>
        ) : null}
        {version && steps && inputs ? (
          <>
            <div className="flex flex-wrap items-center gap-2" data-testid="corporate-inputs">
              <span className="text-sm font-semibold">{fm(m.inputs)}</span>
              <Chip onClick={() => setDialog("profile")}>
                {fm(m.chipCcpc, { value: inputs.profile.ccpc ? "yes" : "no" })}
              </Chip>
              <Chip onClick={() => setDialog("profile")}>
                {fm(m.chipShare, { share: inputs.profile.business_limit_share })}
              </Chip>
              {inputs.profile.business_limit_reduction !== "0.00" ? (
                <Chip onClick={() => setDialog("profile")}>
                  {fm(m.chipReduction, { reduction: inputs.profile.business_limit_reduction })}
                </Chip>
              ) : null}
              {inputs.profile.allocations.map((row) => (
                <Chip key={row.province} onClick={() => setDialog("profile")}>
                  {fm(m.chipAllocation, { province: row.province, percent: row.percent })}
                </Chip>
              ))}
              <Chip onClick={() => setDialog("payments")}>
                {fm(m.chipPaid, { amount: money(steps.balance.paid) })}
              </Chip>
              <span className="flex items-center gap-2">
                <label htmlFor="corporate-loss" className="text-sm font-semibold">
                  {fm(m.lossToApply)}
                </label>
                <Input
                  id="corporate-loss"
                  className="w-32 text-end"
                  inputMode="decimal"
                  value={loss ?? data.loss_to_apply ?? ""}
                  placeholder={steps.loss.maximum}
                  aria-describedby="corporate-loss-hint"
                  onChange={(event) => setLoss(event.target.value)}
                />
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={applyLoss}
                  disabled={busy || loss === null}
                >
                  {fm(m.applyLoss)}
                </Button>
                <span id="corporate-loss-hint" className="text-xs text-fg-muted">
                  {fm(m.lossHint, { maximum: money(steps.loss.maximum) })}
                </span>
              </span>
            </div>
            <div className="flex flex-wrap justify-end gap-3">
              <Button variant="secondary" onClick={() => void compute()} disabled={busy}>
                {busy ? fm(m.computing) : fm(m.recompute)}
              </Button>
              <Button
                variant="secondary"
                aria-expanded={showVersions}
                onClick={() => setShowVersions((open) => !open)}
              >
                {fm(m.versions)}
              </Button>
              {version.status === "draft" ? (
                <Button
                  variant="primary"
                  onClick={() => setDialog("confirm")}
                  disabled={Boolean(data.stale)}
                  aria-describedby={data.stale ? "corporate-confirm-hint" : undefined}
                >
                  {fm(m.confirm)}
                </Button>
              ) : null}
            </div>
            {data.stale && version.status === "draft" ? (
              <p id="corporate-confirm-hint" className="text-end text-sm text-fg-muted">
                {fm(m.confirmStale)}
              </p>
            ) : null}
            {justConfirmed ? <ConfirmedNotice org={org} data={data} /> : null}
            {showVersions ? (
              <VersionsPanel
                key={version.number}
                org={org}
                year={year}
                confirmedNumber={data.confirmed?.number ?? null}
              />
            ) : null}
            {data.changes_since_confirmed && data.changes_since_confirmed.from ? (
              <DiffTable diff={data.changes_since_confirmed} />
            ) : null}
            <div className="grid gap-6 lg:grid-cols-[1fr_20rem]">
              <Waterfall org={org} year={year} steps={steps} />
              <aside
                aria-labelledby="corporate-summary"
                className="flex h-fit flex-col gap-2 rounded-md border border-border p-4"
              >
                <h2 id="corporate-summary" className="text-lg font-semibold">
                  {fm(m.summary)}
                </h2>
                <dl className="text-sm">
                  {[
                    [fm(m.taxableIncome), version.totals.taxable_income],
                    [fm(m.federalShort), version.totals.federal_tax],
                    ...steps.provincial.provinces.map((p) => [p.province, p.total]),
                    [fm(m.totalTax), version.totals.total_tax],
                    [fm(m.paid), version.totals.paid],
                  ].map(([label, value]) => (
                    <div key={label} className="flex justify-between border-b border-border py-1">
                      <dt>{label}</dt>
                      <dd className="font-semibold tabular-nums">{money(value ?? "0.00")}</dd>
                    </div>
                  ))}
                  <div className="flex justify-between py-1 font-bold">
                    <dt>
                      {steps.balance.position === "refund"
                        ? fm(m.refund)
                        : fm(m.owing, { date: day(steps.balance.due_date) })}
                    </dt>
                    <dd className="tabular-nums" data-testid="corporate-balance">
                      {money(version.totals.balance)}
                    </dd>
                  </div>
                </dl>
              </aside>
            </div>
          </>
        ) : null}
        {data.disclaimer ? (
          <aside
            aria-labelledby="corporate-disclaimer"
            className="flex flex-col gap-1 rounded-md border border-border bg-surface-muted p-4 text-sm"
            data-testid="corporate-disclaimer"
          >
            <h2 id="corporate-disclaimer" className="text-base font-semibold">
              {data.disclaimer.title}
            </h2>
            <p>{data.disclaimer.body}</p>
            <p>{data.disclaimer.rates}</p>
            <p className="text-fg-muted">{data.disclaimer.not_included}</p>
          </aside>
        ) : null}
        {dialog === "profile" ? (
          <ProfileDialog
            org={org}
            onClose={() => setDialog(null)}
            onSaved={() => {
              setDialog(null);
              void compute();
            }}
          />
        ) : null}
        {dialog === "confirm" ? (
          <ConfirmDialog
            org={org}
            year={year}
            data={data}
            onClose={() => setDialog(null)}
            onConfirmed={(next) => {
              setDialog(null);
              setData(next);
              setNotice(null);
              setJustConfirmed(true);
            }}
          />
        ) : null}
        {dialog === "payments" ? (
          <PaymentsDialog
            org={org}
            year={year}
            onClose={() => setDialog(null)}
            onSaved={() => {
              setDialog(null);
              void compute();
            }}
          />
        ) : null}
      </div>
    </TaxBookFrame>
  );
}

/** The corporate tax computation of `year` (the page passes the URL's year). */
export function CorporateTax({ org, year }: { org: string; year: number }) {
  return <CorporateTaxScreen org={org} year={year} />;
}
